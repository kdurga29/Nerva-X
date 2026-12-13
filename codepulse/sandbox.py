"""Operator-only experimental Docker runner. Not exposed by the public API.

Requires explicit validation attestation and a pinned, preprovisioned runner image.
No source package installation, shell commands, daemon socket mounts or network access.
"""
import base64
import hashlib
import json
import os
import re
import subprocess
import tempfile
import uuid
import threading
import time
import math
from pathlib import Path, PureWindowsPath
from codepulse.validation import safe_path, validate


def docker_command(*arguments):
    """Operator-selected local runtime only; no source-controlled command strings."""
    backend = os.getenv('CODEPULSE_DOCKER_BACKEND', 'native')
    if backend == 'native':
        return ['docker', '--context', 'default', *arguments]
    if backend == 'wsl' and os.name == 'nt':
        distribution = os.getenv('CODEPULSE_WSL_DISTRIBUTION', 'Ubuntu')
        if not re.fullmatch(r'[A-Za-z0-9_.-]{1,80}', distribution):
            raise ValueError('Invalid WSL distribution.')
        return ['wsl.exe', '--distribution', distribution, '--exec', 'docker', '--context', 'default', *arguments]
    raise ValueError('Unsupported local Docker backend.')


def wsl_mount_path(directory):
    path = PureWindowsPath(str(directory))
    if not re.fullmatch(r'[A-Za-z]:', path.drive) or not path.is_absolute():
        raise ValueError('WSL staging requires an absolute local Windows drive path.')
    return '/mnt/' + path.drive[0].lower() + '/' + '/'.join(path.parts[1:])


def policy_hash():
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def daemon_info():
    result = subprocess.run(docker_command('info', '--format', '{{json .}}'),
                            check=True, capture_output=True, timeout=20)
    return json.loads(result.stdout)


def require_validation():
    if os.getenv('CODEPULSE_SANDBOX_VALIDATED') != '1':
        raise RuntimeError('Sandbox is not validated; imported execution is disabled.')
    mode = os.getenv('CODEPULSE_SANDBOX_MODE', 'disabled' if os.getenv('CODEPULSE_ENV', 'development') == 'production' else 'local-docker')
    if os.getenv('CODEPULSE_ENV', 'development') == 'production' or mode != 'local-docker':
        raise RuntimeError('Local Docker sandbox is disabled outside explicit local opt-in.')
    try:
        record = json.loads(Path(os.getenv('CODEPULSE_SANDBOX_ATTESTATION', '.codepulse/sandbox-attestation.json')).read_text(encoding='utf-8'))
        info = daemon_info()
        image = os.getenv('CODEPULSE_RUNNER_IMAGE', '')
        valid = (record['policy_sha256'] == policy_hash() and record['daemon_id'] == info['ID']
                 and image in record['images'] and 0 <= time.time()-record['validated_at'] < 7*86400
                 and info['OSType'] == 'linux' and 'name=userns' in info['SecurityOptions']
                 and any(s.startswith('name=seccomp') for s in info['SecurityOptions']))
        if not valid:
            raise ValueError('Stale or mismatched sandbox attestation.')
        return record
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        raise RuntimeError('Sandbox is not validated for this daemon, policy and image.') from error


def parse_report(xml):
    from defusedxml.ElementTree import fromstring
    grouped={}
    for test in fromstring(xml).iter('testcase'):
        error=test.find('error')
        message=error.get('message','').lower() if error is not None else ''
        phase='teardown' if 'teardown' in message else 'setup' if 'setup' in message else 'call'
        key=(test.get('classname'),test.get('name'))
        duration=float(test.get('time','0'))
        if not math.isfinite(duration) or duration<0:
            raise ValueError('Invalid test duration.')
        observation={'name':key[1],'class':key[0],'duration_seconds':duration,
                     'state':'failed' if test.find('failure') is not None or error is not None else 'skipped' if test.find('skipped') is not None else 'passed',
                     'traceback':next((c.text or '' for c in test if c.tag in {'failure','error'}),'')[:10000],
                     'phases':[phase]}
        if key not in grouped:
            grouped[key]=observation
        else:
            previous=grouped[key]
            if phase in previous['phases']:
                raise ValueError('Duplicate test identity in the same execution phase.')
            previous['phases'].append(phase)
            previous['duration_seconds']+=duration
            previous['state']='failed' if 'failed' in (previous['state'],observation['state']) else 'skipped'
            previous['traceback']=(previous['traceback']+'\n'+observation['traceback'])[:10000]
    return list(grouped.values())


def create_arguments(name, directory, image, tests):
    if not re.fullmatch(r'codepulse-test-[a-f0-9]{32}', name):
        raise ValueError('Invalid container name.')
    if not re.fullmatch(r'(?:[a-zA-Z0-9_./:-]+@)?sha256:[a-f0-9]{64}', image):
        raise ValueError('Runner image must be pinned to a SHA-256 digest.')
    directory = Path(directory).resolve()
    if not directory.is_dir() or ',' in str(directory):
        raise ValueError('Invalid sandbox input directory.')
    if not tests or len(tests) > 200:
        raise ValueError('Select 1–200 test files.')
    for test in tests:
        safe_path(test)
        if not test.endswith('.py') or not (directory/test).is_file():
            raise ValueError('Select existing Python test files only.')
    mounted = wsl_mount_path(directory) if os.getenv('CODEPULSE_DOCKER_BACKEND') == 'wsl' else str(directory)
    return docker_command('create', '--name', name, '--read-only', '--network', 'none', '--cap-drop', 'ALL',
            '--security-opt', 'no-new-privileges', '--pids-limit', '64', '--memory', '256m', '--memory-swap', '256m',
            '--cpus', '1', '--ulimit', 'nofile=128:128', '--user', '65532:65532', '--log-driver', 'none', '--ipc', 'none',
            '--tmpfs', '/tmp:rw,noexec,nosuid,size=67108864,mode=1777', '--workdir', '/tmp',
            '--mount', f'type=bind,source={mounted},target=/workspace,readonly',
            '--env', 'PYTEST_DISABLE_PLUGIN_AUTOLOAD=1', '--env', 'PYTHONDONTWRITEBYTECODE=1', '--env', 'PYTHONPATH=/workspace', '--env', 'HOME=/tmp',
            '--env', 'OPENBLAS_NUM_THREADS=1', '--env', 'OMP_NUM_THREADS=1',
            '--entrypoint', 'python', image, '-I', '/opt/codepulse_runner.py', '-c', '/dev/null', '--rootdir=/workspace',
            '-p', 'no:cacheprovider', '--junitxml=/tmp/results.xml', '--', *tests)


def run(files, tests, timeout=60, *, assets=None):
    require_validation()
    return _execute(files, tests, timeout, assets=assets)


def _execute(files, tests, timeout=60, *, assets=None):
    """Internal executor also used for trusted operator containment probes."""
    if not 1 <= timeout <= 120:
        raise ValueError('Timeout must be 1–120 seconds.')
    validate(files)
    assets = assets or {}
    if len(files)+len(assets) > 2000 or sum(len(s.encode()) for s in files.values())+sum(map(len, assets.values())) > 20*1024*1024:
        raise ValueError('Sandbox staging exceeds source/fixture limits.')
    for path, value in assets.items():
        safe_path(path)
        if path in files or path.endswith('.py') or not isinstance(value, bytes) or len(value) > 500000:
            raise ValueError('Invalid non-source fixture asset.')
    name = 'codepulse-test-' + uuid.uuid4().hex
    with tempfile.TemporaryDirectory(prefix='codepulse-sandbox-') as temporary:
        directory = Path(temporary)
        for path, source in files.items():
            target = directory / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(source, encoding='utf-8')
        for path, value in assets.items():
            target = directory/path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(value)
        arguments = create_arguments(name, directory, os.getenv('CODEPULSE_RUNNER_IMAGE', ''), tests)
        created = False
        try:
            subprocess.run(arguments, check=True, capture_output=True, timeout=20)
            created = True
            # Transfer the report before tmpfs disappears at container shutdown.
            # All container output shares one bounded stream; no host output mount.
            process = subprocess.Popen(docker_command('start', '--attach', name), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            try:
                captured = []
                errors = []
                def read_report():
                    try:
                        captured.append(process.stdout.read(1024 * 1024 + 1))
                    except OSError as error:
                        errors.append(error)
                reader = threading.Thread(target=read_report, daemon=True)
                reader.start()
                reader.join(timeout=timeout)
                if reader.is_alive():
                    process.kill()
                    reader.join(timeout=2)
                    raise subprocess.TimeoutExpired(docker_command('start', '--attach', name), timeout)
                if errors or not captured:
                    raise RuntimeError('Could not read sandbox test results.')
                raw = captured[0]
                if len(raw) > 1024 * 1024:
                    raise RuntimeError('Test report exceeds 1 MB.')
                process.wait(timeout=10)
            finally:
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=10)
            marker=b'\nCODEPULSE_JUNIT_V1:'
            if marker not in raw:
                raise RuntimeError('No valid test report was produced: '+raw[-3000:].decode(errors='replace'))
            xml=base64.b64decode(raw.rsplit(marker,1)[1].splitlines()[0],validate=True)
            if len(xml)>512000:
                raise RuntimeError('Test report exceeds its output budget.')
            state=json.loads(subprocess.check_output(docker_command('inspect',name,'--format','{{json .State}}'),timeout=20))
            exit_code=int(state['ExitCode'])
            outcomes=parse_report(xml)
            return {'exit_code': exit_code, 'tests': outcomes, 'runner_image': os.environ['CODEPULSE_RUNNER_IMAGE'],
                    'source_sha256': hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest(),
                    'assets_sha256': hashlib.sha256(b''.join(p.encode()+b'\0'+hashlib.sha256(v).digest() for p,v in sorted(assets.items()))).hexdigest(),
                    'report_sha256': hashlib.sha256(xml).hexdigest(),
                    'verified': exit_code == 0 and bool(outcomes) and all(t['state'] == 'passed' for t in outcomes)}
        finally:
            if created:
                subprocess.run(docker_command('rm', '--force', name), capture_output=True, timeout=20)

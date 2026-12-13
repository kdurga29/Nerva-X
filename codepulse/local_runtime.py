"""Opt-in configuration for this machine's free, locally provisioned services."""
import json
import os
import subprocess
import threading
import time
import urllib.request
from urllib.error import URLError
from contextlib import contextmanager
from pathlib import Path

_ollama_lock = threading.RLock()
_ollama_helper = None
_ollama_started_by_codepulse = False
_ollama_idle_timer = None
_FULL_SERVICES = ('docker', 'redis-server', 'codepulse-ollama')


def _systemctl(action, unit, timeout=30):
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    if os.name == 'nt':
        command = ['wsl.exe', '-d', os.getenv('CODEPULSE_WSL_DISTRIBUTION', 'Ubuntu'),
                   '-u', 'root', '--', 'systemctl', action, unit]
    else:
        command = ['systemctl', action, unit]
    try:
        return subprocess.run(command, capture_output=True, timeout=timeout,
                              creationflags=flags).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _active(unit):
    return _systemctl('is-active', unit, timeout=10)


def _wsl_keepalive_start():
    global _ollama_helper
    if os.name != 'nt' or (_ollama_helper is not None and _ollama_helper.poll() is None):
        return
    distribution = os.getenv('CODEPULSE_WSL_DISTRIBUTION', 'Ubuntu')
    flags = subprocess.CREATE_NO_WINDOW
    _ollama_helper = subprocess.Popen(
        ['wsl.exe', '-d', distribution, '--', 'cat'], stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
    try:
        subprocess.run(['wsl.exe', '-d', distribution, '--', 'true'], check=True,
                       capture_output=True, timeout=90, creationflags=flags)
    except (OSError, subprocess.SubprocessError) as error:
        _wsl_keepalive_stop()
        raise RuntimeError('Could not start the local WSL AI runtime.') from error


def _wsl_keepalive_stop():
    global _ollama_helper
    helper, _ollama_helper = _ollama_helper, None
    if helper is None:
        return
    try:
        helper.stdin.close()
        helper.wait(timeout=5)
    except (OSError, subprocess.SubprocessError):
        try:
            helper.terminate()
        except OSError:
            pass


def _ollama_ready():
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open('http://127.0.0.1:11434/api/tags', timeout=1) as response:
            return response.status == 200
    except (OSError, ValueError, URLError):
        return False


def ensure_ollama_service():
    """Start only Ollama after an AI request, and keep WSL alive while it serves."""
    global _ollama_started_by_codepulse, _ollama_idle_timer
    with _ollama_lock:
        if _ollama_idle_timer is not None:
            _ollama_idle_timer.cancel()
            _ollama_idle_timer = None
        if _ollama_ready():
            return
        _wsl_keepalive_start()
        already_active = _active('codepulse-ollama')
        if not already_active and not _systemctl('start', 'codepulse-ollama', timeout=45):
            _wsl_keepalive_stop()
            raise RuntimeError('The provisioned local Ollama service could not be started.')
        _ollama_started_by_codepulse = not already_active
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            if _ollama_ready():
                return
            time.sleep(.5)
        if _ollama_started_by_codepulse:
            _systemctl('stop', 'codepulse-ollama', timeout=20)
            _ollama_started_by_codepulse = False
        _wsl_keepalive_stop()
        raise RuntimeError('The local Ollama service did not become ready.')


def begin_ollama_activity():
    """Cancel idle shutdown while a new request is entering the model lock."""
    global _ollama_idle_timer
    with _ollama_lock:
        if _ollama_idle_timer is not None:
            _ollama_idle_timer.cancel()
            _ollama_idle_timer = None


def stop_idle_ollama_service():
    """Stop only a service this light-AI process started itself."""
    global _ollama_started_by_codepulse, _ollama_idle_timer
    with _ollama_lock:
        _ollama_idle_timer = None
        if _ollama_started_by_codepulse:
            _systemctl('stop', 'codepulse-ollama', timeout=20)
            _ollama_started_by_codepulse = False
        _wsl_keepalive_stop()


def schedule_ollama_idle_stop():
    global _ollama_idle_timer
    if os.getenv('CODEPULSE_RUNTIME_PROFILE') != 'light-ai':
        return
    seconds = max(30, min(900, int(os.getenv('CODEPULSE_OLLAMA_SERVICE_IDLE_SECONDS', '300'))))
    with _ollama_lock:
        if _ollama_idle_timer is not None:
            _ollama_idle_timer.cancel()
        _ollama_idle_timer = threading.Timer(seconds, stop_idle_ollama_service)
        _ollama_idle_timer.daemon = True
        _ollama_idle_timer.start()


@contextmanager
def services():
    """Keep WSL alive for the API lifetime; close only our own stdin helper."""
    helper=None
    started=[]
    try:
        if os.name=='nt':
            distribution=os.getenv('CODEPULSE_WSL_DISTRIBUTION','Ubuntu')
            helper=subprocess.Popen(['wsl','-d',distribution,'--','cat'],
                                    stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
            # Cold guest startup can exceed the Docker attestation probe's
            # 20-second timeout. Wait for the guest before checking the daemon;
            # this does not start services or bypass attestation.
            subprocess.run(['wsl','-d',distribution,'--','true'],check=True,
                           capture_output=True,timeout=60,creationflags=subprocess.CREATE_NO_WINDOW)
        settings = configure(validate=False)
        for unit in _FULL_SERVICES:
            if not _active(unit):
                if not _systemctl('start', unit, timeout=45):
                    raise RuntimeError(f'Could not start the provisioned {unit} service.')
                started.append(unit)
        from codepulse.sandbox import require_validation
        require_validation()
        yield settings
    finally:
        for unit in reversed(started):
            _systemctl('stop', unit, timeout=30)
        if helper is not None:
            helper.stdin.close()
            try:
                helper.wait(timeout=5)
            except subprocess.TimeoutExpired:
                helper.terminate()
                helper.wait(timeout=5)


def configure(validate=True):
    if os.getenv('CODEPULSE_ENV','development')!='development':
        raise RuntimeError('The local integration profile is for development only.')
    # This opt-in profile shares a small Windows/WSL host with the browser.
    # Bound native BLAS pools before the API/encoder imports NumPy/PyTorch.
    for name in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
        os.environ.setdefault(name,'1')
    root=Path(__file__).resolve().parents[1]
    path=root/'.codepulse/sandbox-attestation.json'
    record=json.loads(path.read_text(encoding='utf-8'))
    if not record.get('images'):
        raise RuntimeError('Validate a pinned Docker runner before enabling local integrations.')
    settings={'CODEPULSE_SANDBOX_MODE':'local-docker',
              'CODEPULSE_DOCKER_BACKEND':'wsl' if os.name=='nt' else 'native',
              'CODEPULSE_SANDBOX_ATTESTATION':str(path),'CODEPULSE_SANDBOX_VALIDATED':'1',
              'CODEPULSE_RUNNER_IMAGE':record.get('default_image',next(iter(record['images']))),
              'CODEPULSE_OLLAMA_MODEL':'qwen2.5-coder:1.5b-instruct-q4_K_M',
              'CODEPULSE_REDIS_URL':'redis://127.0.0.1:6379/0',
              'CODEPULSE_EMBEDDING_BACKEND':'transformers',
              'CODEPULSE_EMBEDDING_MODEL':str(root/'models/codebert-base'),
              'CODEPULSE_RUNTIME_PROFILE':'full-ai','CODEPULSE_MAX_ACTIVE_WORKERS':'1',
              'CODEPULSE_OLLAMA_KEEP_ALIVE':'15s'}
    for name,value in settings.items():
        os.environ.setdefault(name,value)
    if validate:
        from codepulse.sandbox import require_validation
        require_validation()
    return settings


def configure_light():
    """Configure local model paths only; services and weights stay request-lazy."""
    if os.getenv('CODEPULSE_ENV', 'development') != 'development':
        raise RuntimeError('The lightweight AI profile is for local development only.')
    database = os.getenv('CODEPULSE_DATABASE_URL', '')
    if (database and not database.startswith('sqlite:')) or os.getenv('CODEPULSE_DB_HOST'):
        raise RuntimeError('The lightweight AI profile uses SQLite; use full-AI for PostgreSQL.')
    os.environ.setdefault('CODEPULSE_DATABASE_URL', 'sqlite:///./codepulse.db')
    # These services belong to the full profile; do not let .env opt the laptop
    # profile into background Redis workers, Docker execution or their credentials.
    for name in ('CODEPULSE_REDIS_URL', 'CODEPULSE_JOB_BACKEND',
                 'CODEPULSE_SANDBOX_MODE', 'CODEPULSE_DOCKER_BACKEND', 'CODEPULSE_SANDBOX_VALIDATED',
                 'CODEPULSE_RUNNER_IMAGE', 'CODEPULSE_SANDBOX_ATTESTATION'):
        os.environ.pop(name, None)
    for name in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS',
                 'NUMEXPR_NUM_THREADS'):
        os.environ[name] = '1'
    os.environ['TOKENIZERS_PARALLELISM'] = 'false'
    root = Path(__file__).resolve().parents[1]
    settings = {'CODEPULSE_OLLAMA_MODEL': 'qwen2.5-coder:1.5b-instruct-q4_K_M',
                'CODEPULSE_EMBEDDING_BACKEND': 'transformers',
                'CODEPULSE_EMBEDDING_MODEL': str(root / 'models/codebert-base'),
                'CODEPULSE_OLLAMA_KEEP_ALIVE': '10s',
                'CODEPULSE_OLLAMA_AUTOSTART': '1',
                'CODEPULSE_OLLAMA_SERVICE_IDLE_SECONDS': '300',
                'CODEPULSE_MAX_ACTIVE_WORKERS': '1',
                'CODEPULSE_RUNTIME_PROFILE': 'light-ai'}
    for name, value in settings.items():
        os.environ.setdefault(name, value)
    os.environ['CODEPULSE_OLLAMA_KEEP_ALIVE'] = '10s'
    os.environ['CODEPULSE_OLLAMA_AUTOSTART'] = '1'
    os.environ['CODEPULSE_RUNTIME_PROFILE'] = 'light-ai'
    return settings

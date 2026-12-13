import pytest
from codepulse.sandbox import run, create_arguments


def test_execution_is_disabled_without_attestation(monkeypatch):
    monkeypatch.delenv('CODEPULSE_SANDBOX_VALIDATED', raising=False)
    with pytest.raises(RuntimeError, match='not validated'):
        run({'test_a.py': 'def test_a(): pass'}, ['test_a.py'])


def test_execution_is_disabled_in_production_even_with_local_attestation(monkeypatch):
    monkeypatch.setenv('CODEPULSE_SANDBOX_VALIDATED', '1')
    monkeypatch.setenv('CODEPULSE_ENV', 'production')
    monkeypatch.setenv('CODEPULSE_SANDBOX_MODE', 'local-docker')
    with pytest.raises(RuntimeError, match='disabled outside explicit local opt-in'):
        run({'test_a.py': 'def test_a(): pass'}, ['test_a.py'])


def test_container_security_arguments_and_input_validation(tmp_path):
    (tmp_path/'test_a.py').write_text('def test_a(): pass')
    name = 'codepulse-test-' + 'a'*32
    image = 'codepulse-runner@sha256:' + 'b'*64
    args = create_arguments(name, tmp_path, image, ['test_a.py'])
    assert args[args.index('--network')+1] == 'none'
    assert args[args.index('--cap-drop')+1] == 'ALL'
    assert '--read-only' in args and '--user' in args and '--pids-limit' in args
    assert '--memory' in args and '--cpus' in args and 'no-new-privileges' in args
    assert args[args.index('--entrypoint')+1] == 'python'
    assert args[args.index('--workdir')+1] == '/tmp'
    assert 'PYTHONPATH=/workspace' in args
    assert '-I' in args and '/opt/codepulse_runner.py' in args
    assert all('docker.sock' not in a for a in args)
    with pytest.raises(ValueError):
        create_arguments(name, tmp_path, 'mutable:latest', ['test_a.py'])
    with pytest.raises(ValueError):
        create_arguments(name, tmp_path, image, ['--override-ini=evil'])


def test_patch_verification_requires_real_matching_regressions():
    from codepulse.verification import compare_runs
    # Explicit observation fixtures test comparison logic, not actual execution.
    before = {'exit_code': 0, 'tests': [{'class': 'test_a', 'name': 'test_f', 'state': 'passed'}]}
    changed = {'exit_code': 1, 'tests': [{'class': 'test_a', 'name': 'test_f', 'state': 'failed'}]}
    assert compare_runs(before, changed, before)['verified']
    assert not compare_runs(before, before, before)['verified']
    removed = {'exit_code': 0, 'tests': []}
    assert not compare_runs(before, changed, removed)['verified']


def test_candidate_cannot_edit_tests_or_execute_without_approval():
    from codepulse.verification import verify_candidate
    files = {'a.py': 'def f(): return 1', 'test_a.py': 'def test_a(): pass'}
    with pytest.raises(ValueError, match='approval'):
        verify_candidate(files, files, 'a.py', 'def f(): return 2', ['test_a.py'])
    with pytest.raises(ValueError, match='unchanged'):
        verify_candidate(files, files, 'test_a.py', 'def test_a(): return', ['test_a.py'], approved=True)


def test_local_wsl_mount_translation_and_backend_allowlist(monkeypatch):
    from codepulse.sandbox import wsl_mount_path, docker_command
    assert wsl_mount_path('C:/Users/Example User/staging') == '/mnt/c/Users/Example User/staging'
    with pytest.raises(ValueError):
        wsl_mount_path('//remote/share/staging')
    monkeypatch.setenv('CODEPULSE_DOCKER_BACKEND', 'shell-command')
    with pytest.raises(ValueError):
        docker_command('version')


def test_junit_call_and_teardown_failures_are_one_test_but_duplicate_calls_reject():
    from codepulse.sandbox import parse_report
    # Regression fixture for actual pytest/nose JUnit output measured on tqdm.
    xml=b'<testsuites><testsuite><testcase classname="t" name="test_a" time="0.1"><failure>call failed</failure></testcase><testcase classname="t" name="test_a" time="0.2"><error message="failed on teardown">cleanup failed</error></testcase></testsuite></testsuites>'
    result=parse_report(xml)
    assert len(result)==1 and result[0]['state']=='failed'
    assert result[0]['phases']==['call','teardown']
    with pytest.raises(ValueError,match='same execution phase'):
        parse_report(xml.replace(b'failed on teardown',b'other error'))

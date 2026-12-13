import io
import json
import time
import zipfile
import pytest
from fastapi.testclient import TestClient
from hypothesis import given, strategies as st
from codepulse.api import app
from codepulse import security, storage
from codepulse.validation import safe_path, unpack, validate
from codepulse_core.engine import analyze, index
from codepulse.retrieval import chunks, search
from auth_test import install_auth_claims, sign_in, sign_out


@pytest.fixture
def client(tmp_path, monkeypatch):
    install_auth_claims(monkeypatch)
    monkeypatch.setenv('CODEPULSE_DATABASE_URL', 'sqlite:///' + str(tmp_path / 'test.db'))
    monkeypatch.delenv('CODEPULSE_ENV', raising=False)
    monkeypatch.delenv('CODEPULSE_REDIS_URL', raising=False)
    monkeypatch.delenv('CODEPULSE_OLLAMA_MODEL', raising=False)
    monkeypatch.delenv('CODEPULSE_EMBEDDING_MODEL', raising=False)
    monkeypatch.delenv('CODEPULSE_SANDBOX_VALIDATED', raising=False)
    storage.database.cache_clear()
    security._buckets.clear()
    with TestClient(app) as client:
        yield client
    storage.database()[0].dispose()
    storage.database.cache_clear()


def register(client, email='developer@example.com'):
    return sign_in(client, email)


def setup_project(client):
    register(client)
    project = client.post('/api/projects', json={'name': 'Checkout'}).json()
    root = '/api/projects/' + project['id']
    files = {'shop.py': 'def subtotal(x,y): return x+y\ndef checkout(x,y): return subtotal(x,y)',
             'tests/test_shop.py': 'from shop import checkout\ndef test_checkout(): assert checkout(1,2)==3'}
    snapshot = client.post(root + '/snapshots', json={'label': 'main', 'files': files}).json()
    assert 'id' in snapshot, snapshot
    return root, snapshot, files


def test_session_lifecycle_and_cookies(client):
    assert client.get('/api/projects').status_code == 401
    response = register(client)
    assert client.get('/api/auth/me').json()['email'] == 'developer@example.com'
    sign_out(client)
    assert client.get('/api/auth/me').status_code == 401
    assert client.post('/api/auth/login', json={'email': 'developer@example.com', 'password': 'legacy'}).status_code in {404, 405}
    register(client)


def test_profile_photo_is_validated_owned_and_preserves_workspace(client):
    register(client)
    project = client.post('/api/projects', json={'name': 'Profile ownership'}).json()
    tiny_png = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jg2kAAAAASUVORK5CYII='
    response = client.put('/api/profile', json={'profile_picture': tiny_png})
    assert response.status_code == 200
    assert response.json()['profile_picture'] == tiny_png
    assert client.get('/api/profile').json()['profile_picture'] == tiny_png
    assert client.get('/api/auth/me').json()['profile_picture'] == tiny_png
    assert any(item['id'] == project['id'] for item in client.get('/api/projects').json())
    assert client.put('/api/profile', json={'profile_picture': 'data:image/png;base64,Zm9v'}).status_code == 422
    assert client.put('/api/profile', json={'profile_picture': None}).status_code == 200
    assert client.get('/api/profile').json()['profile_picture'] is None


def test_profile_photo_requires_authentication(client):
    assert client.get('/api/profile').status_code == 401
    assert client.put('/api/profile', json={'profile_picture': None}).status_code == 401


def test_ownership_source_patches_history_and_deletion(client):
    root, snapshot, files = setup_project(client)
    patch = client.post(root + '/patches', json={'snapshot_id': snapshot['id'], 'path': 'shop.py',
        'corrected': files['shop.py'].replace('x+y', 'x-y'), 'explanation': 'Candidate only; shop.py:1 arithmetic.'}).json()
    assert patch['state'] == 'proposed' and not patch['verified']
    assert client.post(root + '/patches/' + patch['id'] + '/verify').status_code == 409
    approved = client.post(root + '/patches/' + patch['id'] + '/decision', json={'decision': 'approved'}).json()
    assert approved['state'] == 'approved' and not approved['verified']
    assert client.post(root + '/patches/' + patch['id'] + '/verify').status_code == 503
    assert client.get(root + '/snapshots/' + snapshot['id']).json()['files'] == files
    first_auth = client.headers['Authorization']
    register(client, 'other@example.com')
    assert client.get(root).status_code == 404
    assert client.get(root + '/snapshots/' + snapshot['id']).status_code == 404
    assert client.post(root + '/patches/' + patch['id'] + '/decision', json={'decision': 'rejected'}).status_code == 404
    # Account switches must remove the previous account's scoped cookie before
    # restoring another session; clients may retain both host and global cookies.
    client.headers['Authorization'] = first_auth
    assert client.delete(root).status_code == 200
    assert client.get(root).status_code == 404


def test_jobs_stream_and_compare(client):
    root, snapshot, files = setup_project(client)
    changed = dict(files, **{'shop.py': files['shop.py'].replace('x+y', 'x-y')})
    other = client.post(root + '/snapshots', json={'label': 'changed', 'files': changed}).json()
    response = client.post(root + '/jobs', json={'snapshot_id': other['id'], 'before_id': snapshot['id']})
    assert response.status_code == 202, response.text
    job_id = response.json()['id']
    with client.stream('GET', root + '/jobs/' + job_id + '/events') as stream:
        messages = [json.loads(line[6:]) for line in stream.iter_lines() if line.startswith('data: ')]
    assert messages[-1]['state'] == 'completed', messages
    result = messages[-1]['result']
    assert result['changes']['shop.subtotal']['kind'] == 'body'
    assert result['summary']['recommended'] == 1
    assert client.get(root).json()['history'][0]['result'] == result


def test_cancel_is_terminal(client, monkeypatch):
    root, snapshot, _ = setup_project(client)
    from codepulse import jobs
    # Hold queued work so cancellation is deterministic; release queue token after test.
    monkeypatch.setattr(jobs, 'submit', lambda *args: None)
    job = client.post(root + '/jobs', json={'snapshot_id': snapshot['id'], 'symbol': 'shop.subtotal'}).json()
    try:
        result = client.post(root + '/jobs/' + job['id'] + '/cancel').json()
        assert result['state'] == 'cancelled'
        assert not jobs.advance(job['id'], 'completed', 100, 'must not overwrite')
    finally:
        jobs.capacity.release()


def test_csrf_and_password_policy(client, monkeypatch):
    monkeypatch.setenv('CODEPULSE_ENV', 'development')
    assert client.post('/api/auth/register', json={'email': 'a@b.c', 'password': 'legacy'}).status_code in {404, 405}
    local_frontend = client.post('/api/auth/login', json={'email': 'synthetic-missing@example.invalid'},
                                 headers={'Origin': 'http://127.0.0.1:3001'})
    assert local_frontend.status_code in {404, 405}
    assert client.post('/api/projects', json={'name': 'x'}, headers={'Origin': 'https://attacker.invalid'}).status_code == 403
    assert client.get('/api/health').headers['x-content-type-options'] == 'nosniff'


@pytest.mark.parametrize('path', ['../x.py', '/x.py', 'C:/x.py', 'a\\x.py', 'a/../x.py', './a.py', 'a//x.py', 'x.py\0', 'CON.py', 'NUL/x.py', 'a./x.py'])
def test_path_rejection(path):
    with pytest.raises(ValueError):
        safe_path(path)


def test_archive_duplicates_and_symlinks():
    for link in [False, True]:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as archive:
            if link:
                entry = zipfile.ZipInfo('link.py'); entry.external_attr = 0o120777 << 16
                archive.writestr(entry, 'target')
            else:
                archive.writestr('a.py', 'pass')
                with pytest.warns(UserWarning):
                    archive.writestr('a.py', 'pass')
        with pytest.raises(ValueError):
            unpack(buffer.getvalue())


@given(st.text(alphabet='abcdefghijklmnopqrstuvwxyz0123456789_', min_size=1, max_size=30))
def test_safe_source_names(name):
    validate({name + '.py': 'def function(): return 1'})


def test_javascript_typescript_cross_file():
    files = {'core.ts': 'export function total(x: number) { return x * 2; }',
             'api.ts': 'import { total as sum } from "./core"; export const checkout = (x:number) => sum(x);',
             'test_api.ts': 'import { checkout } from "./api"; function test_checkout(){ return checkout(1); }'}
    symbols, graph, warnings, _ = index(files)
    assert graph['api.checkout'] == {'core.total'}
    assert graph['test_api.test_checkout'] == {'api.checkout'}
    result = analyze(files, changed='core.total')
    assert len(result['affected']) == 3 and len(result['tests']) == 1
    assert warnings


def test_cycles_and_file_level_changes():
    before = {'a.py': 'def f(): return g()\ndef g(): return f()'}
    after = {'a.py': 'flag = True\ndef f(): return g()\ndef g(): return f()'}
    result = analyze(after, before=before)
    assert not result['changes']
    assert result['file_changes'] == [{'file': 'a.py', 'kind': 'modified'}]
    assert result['cycles'] == [['a.f', 'a.g']]


def test_syntax_chunk_lines_and_missing_semantic_fallback(monkeypatch):
    files = {'a.py': 'import os\n\ndef checkout():\n    return 2\n'}
    result = chunks(files)
    function = next(c for c in result if c['symbol'] == 'a.checkout')
    assert function['line'] == 3 and function['end'] == 4
    monkeypatch.setenv('CODEPULSE_EMBEDDING_MODEL', 'missing-local-model')
    from codepulse import retrieval
    def unavailable(*args):
        raise OSError('unavailable')
    monkeypatch.setattr(retrieval, 'semantic_scores', unavailable)
    evidence, info = search(files, 'checkout')
    assert evidence[0]['file'] == 'a.py'
    assert not info['semantic_available'] and 'warning' in info


def test_onnx_semantic_backend_falls_back_without_optional_runtime(monkeypatch):
    monkeypatch.setenv('CODEPULSE_EMBEDDING_MODEL', 'missing-quantized-model')
    monkeypatch.setenv('CODEPULSE_EMBEDDING_BACKEND', 'onnx')
    from codepulse import retrieval
    retrieval.encoder.cache_clear()
    evidence, info = search({'a.py': 'def checkout():\n    return 2\n'}, 'checkout')
    assert evidence and not info['semantic_available'] and 'warning' in info


def test_investigation_does_not_execute_source(client):
    root, snapshot, _ = setup_project(client)
    result = client.post(root + '/investigate', json={'snapshot_id': snapshot['id'], 'symbol': 'shop.subtotal', 'question': 'subtotal'}).json()
    assert not result['repository_modified']
    assert result['actions'] == 4
    assert result['trace'][2]['kind'] == 'static prediction'
    assert result['evidence']


def test_repository_wide_async_investigation_and_ownership(client):
    import time
    root, snapshot, _ = setup_project(client)
    response = client.post(root + '/investigations', json={'snapshot_id':snapshot['id'], 'question':'How does subtotal work?'})
    assert response.status_code == 202
    task_id = response.json()['id']
    for _ in range(100):
        response = client.get(root + '/investigations/' + task_id)
        task = response.json()
        if task['state'] not in {'queued','running'}:
            break
        time.sleep(.02)
    assert task['state'] == 'completed', task
    assert task['result']['scope'] == 'Entire repository'
    assert task['result']['evidence']
    assert task['result']['generation'] is None
    assert not task['result']['repository_modified']
    assert task['events']
    sign_in(client, 'other-investigator@example.com')
    assert client.get(root + '/investigations/' + task_id).status_code == 404
    assert client.post(root + '/investigations/' + task_id + '/cancel', json={}).status_code == 404


def test_patch_without_final_newline_is_applyable(client, tmp_path):
    import subprocess
    root, snapshot, files = setup_project(client)
    response = client.post(root + '/patches', json={'snapshot_id': snapshot['id'], 'path': 'shop.py',
        'corrected': files['shop.py'].replace('x+y', 'x-y'), 'explanation': 'Candidate; shop.py:1.'})
    assert response.status_code == 201
    (tmp_path/'shop.py').write_bytes(files['shop.py'].encode())
    patch = tmp_path/'candidate.patch'
    patch.write_bytes(response.json()['diff'].encode())
    result = subprocess.run(['git', '-C', str(tmp_path), 'apply', '--check', str(patch)], capture_output=True)
    assert result.returncode == 0, result.stderr.decode()


def test_preferences_and_missing_model_candidate(client):
    root, snapshot, _ = setup_project(client)
    assert client.put('/api/settings', json={'theme': 'dark', 'reduced_motion': True}).status_code == 200
    assert client.get('/api/auth/me').json()['preferences']['reduced_motion']
    response = client.post(root + '/patches/generate', json={'snapshot_id': snapshot['id'], 'path': 'shop.py', 'instruction': 'Fix subtotal'})
    assert response.status_code == 503
    assert not client.get(root).json()['patches']


def test_cross_project_snapshot_cannot_be_referenced(client):
    root, snapshot, files = setup_project(client)
    other = client.post('/api/projects', json={'name': 'Other'}).json()
    assert client.post('/api/projects/'+other['id']+'/jobs', json={'snapshot_id': snapshot['id'], 'symbol': 'shop.subtotal'}).status_code == 404


def test_api_body_budget_and_source_paths(client):
    assert client.post('/api/analyze', json={'files': {'C:/host.py': 'def f(): pass'}, 'symbol': 'host.f'}).status_code == 400
    assert client.post('/api/analyze', content=b' '*(24*1024*1024+1), headers={'Content-Type': 'application/json'}).status_code == 413

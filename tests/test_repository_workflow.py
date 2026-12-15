import pytest
from fastapi.testclient import TestClient
from auth_test import install_auth_claims, sign_in
from codepulse.api import app
from codepulse import security, storage


@pytest.fixture
def client(tmp_path, monkeypatch):
    install_auth_claims(monkeypatch)
    monkeypatch.setenv('CODEPULSE_DATABASE_URL', 'sqlite:///' + str(tmp_path / 'test.db'))
    monkeypatch.delenv('CODEPULSE_ENV', raising=False)
    monkeypatch.delenv('CODEPULSE_REDIS_URL', raising=False)
    storage.database.cache_clear()
    security._buckets.clear()
    with TestClient(app) as test_client:
        yield test_client
    storage.database()[0].dispose()
    storage.database.cache_clear()


def test_project_detail_exposes_tracked_repository_metadata(client, monkeypatch):
    monkeypatch.setattr('codepulse.integrations.github_identity', lambda url, ref=None, verify=False: {
        'url': 'https://github.com/acme/demo', 'full_name': 'acme/demo', 'ref': ref or 'main',
        'default_branch': 'main', 'repository_id': '1'})
    sign_in(client, 'sync@example.com')
    project = client.post('/api/projects', json={'name': 'Sync project'}).json()['id']
    response = client.post(f'/api/projects/{project}/snapshots', json={
        'label': 'main @ abc123', 'files': {'app.py': 'def run(): return 1'},
        'repository_url': 'https://github.com/acme/demo',
        'repository_full_name': 'acme/demo', 'repository_ref': 'main',
        'repository_sha': 'abc123'})
    assert response.status_code == 201
    detail = client.get(f'/api/projects/{project}').json()
    tracked = detail['snapshots'][0]
    assert tracked['repository_full_name'] == 'acme/demo'
    assert tracked['repository_ref'] == 'main'
    assert tracked['repository_sha'] == 'abc123'
    assert tracked['created']


def test_snapshot_cannot_claim_repository_metadata_without_verified_import(client):
    sign_in(client, 'zip@example.test')
    project = client.post('/api/projects', json={'name': 'ZIP project'}).json()['id']
    response = client.post(f'/api/projects/{project}/snapshots', json={
        'label': 'untrusted ZIP', 'files': {'app.py': 'def run(): return 1'},
        'repository_full_name': 'someone/else', 'repository_ref': 'main'})
    assert response.status_code == 400
    assert 'verified GitHub import' in response.json()['detail']


def test_production_frontend_origin_is_allowed_but_unknown_origin_is_rejected(client, monkeypatch):
    monkeypatch.setenv('CODEPULSE_ALLOWED_ORIGINS', 'https://nerva-x.onrender.com')
    allowed = client.post('/api/projects', json={'name': 'origin-check'}, headers={'origin': 'https://nerva-x.onrender.com'})
    rejected = client.post('/api/projects', json={'name': 'origin-check'}, headers={'origin': 'https://untrusted.example'})
    assert allowed.status_code == 401
    assert rejected.status_code == 403

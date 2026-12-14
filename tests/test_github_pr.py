import hashlib
import hmac
import json
import pytest
from fastapi.testclient import TestClient

from auth_test import sign_in
from auth_test import install_auth_claims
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


def test_github_webhook_verifies_and_deduplicates(client, monkeypatch):
    sign_in(client, 'pr@example.com')
    project = client.post('/api/projects', json={'name': 'PR project'}).json()['id']
    root = '/api/projects/' + project
    assert client.post(root + '/snapshots', json={
        'label': 'main', 'files': {'app.py': 'def run(): return 1'},
        'repository_url': 'https://github.com/acme/demo',
        'repository_full_name': 'acme/demo', 'repository_ref': 'main'}).status_code == 201
    monkeypatch.setattr('codepulse.github_pr.pool.submit', lambda *args: None)
    payload = {'action': 'opened', 'number': 7,
               'repository': {'full_name': 'acme/demo'},
               'pull_request': {'title': 'Change run',
                                'base': {'sha': 'base-sha'}, 'head': {'sha': 'head-sha'}}}
    body = json.dumps(payload).encode()
    signature = 'sha256=' + hmac.new(b'test-secret', body, hashlib.sha256).hexdigest()
    headers = {'x-hub-signature-256': signature, 'x-github-delivery': 'delivery-1',
               'x-github-event': 'pull_request'}
    monkeypatch.setenv('CODEPULSE_GITHUB_WEBHOOK_SECRET', 'test-secret')
    response = client.post('/api/github/webhook', content=body, headers=headers)
    assert response.status_code == 200 and response.json()['accepted']
    duplicate = client.post('/api/github/webhook', content=body, headers=headers)
    assert duplicate.json()['duplicate'] is True
    with storage.session() as db:
        assert db.query(storage.PullRequestAnalysis).count() == 1
        assert db.query(storage.GithubWebhookDelivery).count() == 1


def test_github_webhook_rejects_invalid_signature(client, monkeypatch):
    monkeypatch.setenv('CODEPULSE_GITHUB_WEBHOOK_SECRET', 'test-secret')
    response = client.post('/api/github/webhook', content=b'{}', headers={
        'x-hub-signature-256': 'sha256=invalid', 'x-github-delivery': 'delivery-b',
        'x-github-event': 'pull_request'})
    assert response.status_code == 401

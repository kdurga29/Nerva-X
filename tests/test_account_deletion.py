import pytest

from codepulse import storage
from auth_test import install_auth_claims, sign_in


@pytest.fixture
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from codepulse import api
    install_auth_claims(monkeypatch)
    monkeypatch.setenv('CODEPULSE_DATABASE_URL', 'sqlite:///' + str(tmp_path / 'deletion.db'))
    monkeypatch.setenv('CODEPULSE_ENV', 'development')
    monkeypatch.delenv('CODEPULSE_REDIS_URL', raising=False)
    storage.database.cache_clear()
    with TestClient(api.app) as value:
        yield value
    storage.database.cache_clear()


def test_account_deletion_requires_authenticated_explicit_confirmation(client):
    assert client.post('/api/auth/deletion-request', json={'confirmation': 'DELETE'}).status_code == 401
    sign_in(client, 'deletion@example.test')
    assert client.post('/api/auth/deletion-request', json={'confirmation': 'remove'}).status_code == 400
    response = client.post('/api/auth/deletion-request', json={'confirmation': 'DELETE', 'reason': 'Please review this request.'})
    assert response.status_code == 202
    with storage.session() as db:
        request = db.query(storage.AccountDeletionRequest).one()
        assert request.status == 'pending'
        assert db.query(storage.User).count() == 1
        assert db.query(storage.Project).count() == 0


def test_account_deletion_request_is_idempotent_for_pending_request(client):
    sign_in(client, 'repeat-deletion@example.test')
    first = client.post('/api/auth/deletion-request', json={'confirmation': 'DELETE'}).json()
    second = client.post('/api/auth/deletion-request', json={'confirmation': 'DELETE'}).json()
    assert first == second
    with storage.session() as db:
        assert db.query(storage.AccountDeletionRequest).count() == 1

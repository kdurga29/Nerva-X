import pytest
from fastapi import HTTPException
import jwt
import time

from codepulse import security


def test_empty_bearer_token_is_rejected_without_external_lookup(monkeypatch):
    monkeypatch.setenv('AUTH_BACKEND_SECRET', 'x' * 32)
    with pytest.raises(HTTPException) as error:
        security._authjs_claims(' ')
    assert error.value.status_code == 401


def test_authjs_handoff_token_requires_signed_runtime_contract(monkeypatch):
    secret = 'x' * 48
    monkeypatch.setenv('AUTH_BACKEND_SECRET', secret)
    now = int(time.time())
    token = jwt.encode({
        'sub': 'google-sub', 'provider': 'google', 'email': 'owner@example.test',
        'email_verified': True, 'email_verified_source': 'google_profile', 'iss': 'codepulse-frontend', 'aud': 'codepulse-api',
        'iat': now, 'exp': now + 300,
    }, secret, algorithm='HS256')
    assert security._authjs_claims(token)['provider'] == 'google'


def test_oauth_email_matching_is_case_insensitive_and_normalized(tmp_path, monkeypatch):
    monkeypatch.setenv('CODEPULSE_DATABASE_URL', 'sqlite:///' + str(tmp_path / 'identity.db'))
    from codepulse import storage
    storage.database.cache_clear()
    storage.migrate()
    try:
        with storage.session() as db:
            existing = storage.User(email='owner@example.test', password='existing-hash')
            db.add(existing)
            db.commit()
            existing_id = existing.id
        linked = security._authjs_user({'sub': 'google-sub', 'provider': 'google', 'email': ' Owner@Example.Test ', 'email_verified': True, 'email_verified_source': 'google_profile'})
        assert linked.id == existing_id
    finally:
        storage.database()[0].dispose()
        storage.database.cache_clear()

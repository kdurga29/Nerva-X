"""Fail-closed production configuration contracts; not deployment certification."""
import asyncio
import pytest
from codepulse import api
from codepulse.security import production_origins


def test_privileged_or_unknown_runtime_database_role_is_rejected_before_dispatch(monkeypatch):
    """Explicit DB-row contract stub, not a substitute for real PostgreSQL tests."""
    from contextlib import contextmanager
    from types import SimpleNamespace
    monkeypatch.setenv('CODEPULSE_ENV','production')
    monkeypatch.setenv('CODEPULSE_DATABASE_URL','postgresql+psycopg://unused@127.0.0.1/unused')
    monkeypatch.setenv('CODEPULSE_REDIS_URL','redis://127.0.0.1:6379/15')
    monkeypatch.setenv('CODEPULSE_JOB_BACKEND','redis')
    monkeypatch.setenv('CODEPULSE_ALLOWED_ORIGINS','https://codepulse.example')
    monkeypatch.setenv('AUTH_BACKEND_SECRET','s' * 32)
    for privileges in ((True,False,False,False),(False,True,False,False),(False,False,True,False),
                       (False,False,False,True),(False,False,False,None)):
        @contextmanager
        def database():
            yield SimpleNamespace(execute=lambda *_:SimpleNamespace(first=lambda:privileges))
        monkeypatch.setattr(api,'session',database)
        async def start():
            async with api.lifespan(api.app):
                pytest.fail('Unsafe production runtime role was accepted')
        with pytest.raises(RuntimeError,match='restricted PostgreSQL runtime role'):
            asyncio.run(start())


@pytest.mark.parametrize('origin',['*','null','http://codepulse.example','https://codepulse.example/path',
                                  'https://user:secret@codepulse.example','https://codepulse.example?query=1',
                                  'https://*.codepulse.example','https://codepulse.example,'])
def test_production_rejects_invalid_origin_before_database_access(monkeypatch,origin):
    monkeypatch.setenv('CODEPULSE_ENV','production')
    monkeypatch.setenv('CODEPULSE_DATABASE_URL','postgresql+psycopg://unused@127.0.0.1/unused')
    monkeypatch.setenv('CODEPULSE_REDIS_URL','redis://127.0.0.1:6379/15')
    monkeypatch.setenv('CODEPULSE_ALLOWED_ORIGINS',origin)
    monkeypatch.setenv('AUTH_BACKEND_SECRET','s' * 32)
    def database_must_not_be_reached():
        pytest.fail('Invalid production origin reached database startup.')
    monkeypatch.setattr(api,'session',database_must_not_be_reached)
    async def start():
        async with api.lifespan(api.app):
            pytest.fail('Invalid production configuration was accepted.')
    with pytest.raises(RuntimeError,match='HTTPS origins'):
        asyncio.run(start())


def test_valid_explicit_https_origins_and_secure_production_cookie(monkeypatch):
    from fastapi import Response
    from codepulse.security import create_login
    from codepulse.storage import User
    monkeypatch.setenv('CODEPULSE_ENV','production')
    monkeypatch.setenv('CODEPULSE_ALLOWED_ORIGINS','https://codepulse.example,https://review.example:8443')
    assert production_origins()==('https://codepulse.example','https://review.example:8443')
    class SessionContract:
        def add(self,item): self.item=item
        def commit(self): pass
    response=Response()
    create_login(SessionContract(),User(id='contract-user'),response)
    cookie=response.headers['set-cookie'].lower()
    assert 'secure' in cookie and 'httponly' in cookie and 'samesite=strict' in cookie

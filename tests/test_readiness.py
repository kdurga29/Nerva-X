from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from codepulse import api, worker


def test_readiness_identifies_missing_worker_heartbeat(monkeypatch):
    monkeypatch.setenv('CODEPULSE_JOB_BACKEND', 'redis')
    monkeypatch.delenv('CODEPULSE_REDIS_URL', raising=False)

    class Database:
        def __init__(self):
            self.calls = 0

        def execute(self, _query):
            self.calls += 1
            return SimpleNamespace(scalars=lambda: {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12})

    @contextmanager
    def database():
        yield Database()

    monkeypatch.setattr(api, 'session', database)
    monkeypatch.setattr(worker, 'heartbeat_status', lambda: {'healthy': False, 'heartbeats': 0, 'error': 'ConnectionError'})
    with pytest.raises(HTTPException, match='Worker readiness failed'):
        api.ready()

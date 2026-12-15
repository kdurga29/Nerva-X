import json
import time

import pytest

from codepulse import storage


@pytest.fixture
def recovery_db(tmp_path, monkeypatch):
    monkeypatch.setenv('CODEPULSE_DATABASE_URL', f'sqlite:///{tmp_path / "recovery.db"}')
    monkeypatch.setenv('CODEPULSE_REDIS_URL', 'redis://unused')
    storage.database.cache_clear()
    storage.migrate()
    user = storage.User(email='recovery@example.test', password='x')
    with storage.session() as db:
        db.add(user)
        db.flush()
        project = storage.Project(owner=user.id, name='Recovery')
        db.add(project)
        db.flush()
        snapshot = storage.Snapshot(project_id=project.id, label='source', files=json.dumps({'a.py': 'def f(): return 1'}))
        db.add(snapshot)
        db.flush()
        job = storage.Job(project_id=project.id, snapshot_id=snapshot.id, state='running')
        db.add(job)
        db.flush()
        item = storage.WorkItem(id=job.id, project_id=project.id, owner=user.id, kind='analysis',
                                payload=json.dumps({'snapshot_id': snapshot.id, 'job_id': job.id}),
                                state='running', attempts=3, lease='stale', lease_until=time.time() - 1)
        db.add(item)
        db.commit()
        ids = (item.id, job.id)
    yield ids
    storage.database.cache_clear()


def test_reconcile_marks_exhausted_analysis_failed_and_syncs_job(recovery_db, monkeypatch):
    from codepulse import worker

    class FakeRedis:
        def zadd(self, *args, **kwargs):
            pytest.fail('exhausted work must not be requeued')

    monkeypatch.setattr(worker, 'client', lambda *args, **kwargs: FakeRedis())
    worker.reconcile()
    with storage.session() as db:
        item = db.get(storage.WorkItem, recovery_db[0])
        job = db.get(storage.Job, recovery_db[1])
        assert item.state == 'failed'
        assert job.state == 'failed'
        assert job.message == 'Worker retry limit reached'


def test_worker_diagnostics_is_bounded_when_dispatch_is_disabled(monkeypatch):
    from codepulse import worker

    monkeypatch.delenv('CODEPULSE_JOB_BACKEND', raising=False)
    monkeypatch.setenv('CODEPULSE_MAX_ACTIVE_WORKERS', '99')
    result = worker.diagnostics()
    assert result['enabled'] is False
    assert result['max_active_workers'] == 4
    assert set(result) >= {'enabled', 'max_active_workers', 'rss_mib'}

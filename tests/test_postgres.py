"""Real PostgreSQL tests. Use a temporary schema; never delete an existing database."""
import os
import uuid
import pytest
from sqlalchemy import create_engine, text, select
from sqlalchemy.engine import make_url
from fastapi.testclient import TestClient
from codepulse import storage, security
from codepulse.api import app
from auth_test import install_auth_claims, sign_in

pytestmark = pytest.mark.skipif(not os.getenv('CODEPULSE_TEST_DATABASE_URL'),
                                reason='Real PostgreSQL test URL is not configured.')


@pytest.fixture
def postgres_client(monkeypatch):
    install_auth_claims(monkeypatch)
    base_url = make_url(os.environ['CODEPULSE_TEST_DATABASE_URL'])
    if base_url.get_backend_name() != 'postgresql':
        pytest.fail('PostgreSQL validation cannot run against a SQLite substitute.')
    schema = 'codepulse_test_' + uuid.uuid4().hex
    admin = create_engine(base_url, isolation_level='AUTOCOMMIT')
    with admin.connect() as connection:
        connection.execute(text('CREATE SCHEMA ' + schema))
    scoped = base_url.update_query_dict({'options': '-csearch_path=' + schema})
    monkeypatch.setenv('CODEPULSE_DATABASE_URL', scoped.render_as_string(hide_password=False))
    monkeypatch.setenv('CODEPULSE_ENV', 'development')
    monkeypatch.delenv('CODEPULSE_REDIS_URL', raising=False)
    storage.database.cache_clear()
    security._buckets.clear()
    try:
        with TestClient(app) as client:
            yield client
    finally:
        storage.database()[0].dispose()
        storage.database.cache_clear()
        # Only the exact random schema created by this fixture is eligible for cleanup.
        assert schema.startswith('codepulse_test_') and len(schema) == 47
        with admin.connect() as connection:
            connection.execute(text('DROP SCHEMA ' + schema + ' CASCADE'))
        admin.dispose()


def test_postgresql_migration_and_project_workflow(postgres_client):
    client = postgres_client
    assert client.get('/api/ready').json()['status'] == 'ready'
    sign_in(client, 'postgres-test@example.com')
    project = client.post('/api/projects', json={'name': 'PostgreSQL validation'}).json()
    root = '/api/projects/' + project['id']
    snapshot = client.post(root + '/snapshots', json={'label': 'observed', 'files': {
        'a.py': 'def f(): return 1', 'test_a.py': 'from a import f\ndef test_f(): assert f()==1'}}).json()
    job = client.post(root + '/jobs', json={'snapshot_id': snapshot['id'], 'symbol': 'a.f'}).json()
    with client.stream('GET', root + '/jobs/' + job['id'] + '/events') as response:
        import json
        states = [json.loads(line[6:]) for line in response.iter_lines() if line.startswith('data: ')]
    assert states[-1]['state'] == 'completed'
    assert states[-1]['result']['summary']['recommended'] == 1
    assert client.delete(root).status_code == 200
    with storage.session() as db:
        assert not list(db.scalars(select(storage.Snapshot)))
        assert not list(db.scalars(select(storage.Job)))


def test_postgresql_migration_is_idempotent(postgres_client):
    storage.migrate()
    storage.migrate()
    with storage.session() as db:
        assert sorted(v.version for v in db.scalars(select(storage.SchemaVersion))) == [1,2,3,4,5]

import os
import time
from concurrent.futures import ThreadPoolExecutor
import pytest
from sqlalchemy import select,func
from test_audit_regressions import client
from test_postgres import postgres_client
from codepulse import storage
from auth_test import install_auth_claims, sign_in


def test_project_quota_is_atomic_across_concurrent_requests(client):
    owner=client.get('/api/auth/me').json()['id']
    with storage.session() as db:
        db.add_all([storage.Project(owner=owner,name='Existing '+str(i)) for i in range(19)]);db.commit()
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses=list(pool.map(lambda i:client.post('/api/projects',json={'name':'Concurrent '+str(i)}),range(8)))
    assert sorted(r.status_code for r in responses)==[201]+[409]*7
    with storage.session() as db:
        assert db.scalar(select(func.count()).select_from(storage.Project).where(storage.Project.owner==owner))==20


def test_patch_quota_is_atomic_across_concurrent_requests(client):
    project=client.post('/api/projects',json={'name':'Patch concurrency'}).json()['id']
    root='/api/projects/'+project
    snapshot=client.post(root+'/snapshots',json={'label':'source','files':{'a.py':'def f(): return 1'}}).json()['id']
    with storage.session() as db:
        db.add_all([storage.Patch(project_id=project,snapshot_id=snapshot,path='a.py',original='def f(): return 1',corrected='def f(): return 2',explanation='unverified',diff='existing') for _ in range(99)])
        db.commit()
    payload={'snapshot_id':snapshot,'path':'a.py','corrected':'def f(): return 3','explanation':'unverified'}
    with ThreadPoolExecutor(max_workers=2) as pool:responses=list(pool.map(lambda _:client.post(root+'/patches',json=payload),range(8)))
    assert sorted(r.status_code for r in responses)==[201]+[409]*7


@pytest.mark.skipif(not os.getenv('CODEPULSE_TEST_DATABASE_URL'),reason='Requires an isolated PostgreSQL test URL.')
def test_postgres_project_quota_is_atomic_across_concurrent_requests(postgres_client):
    owner=sign_in(postgres_client, 'quota-project@example.test').json()['id']
    with storage.session() as db:
        db.add_all([storage.Project(owner=owner,name='Existing '+str(i)) for i in range(19)]);db.commit()
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses=list(pool.map(lambda i:postgres_client.post('/api/projects',json={'name':'Concurrent '+str(i)}),range(2)))
    assert sorted(r.status_code for r in responses)==[201,409]
    with storage.session() as db:
        assert db.scalar(select(func.count()).select_from(storage.Project).where(storage.Project.owner==owner))==20


@pytest.mark.skipif(not os.getenv('CODEPULSE_TEST_DATABASE_URL'),reason='Requires an isolated PostgreSQL test URL.')
def test_postgres_patch_quota_is_atomic_across_concurrent_requests(postgres_client):
    sign_in(postgres_client, 'quota-patch@example.test')
    project=postgres_client.post('/api/projects',json={'name':'Patch concurrency'}).json()['id']
    root='/api/projects/'+project
    snapshot=postgres_client.post(root+'/snapshots',json={'label':'source','files':{'a.py':'def f(): return 1'}}).json()['id']
    with storage.session() as db:
        db.add_all([storage.Patch(project_id=project,snapshot_id=snapshot,path='a.py',original='def f(): return 1',corrected='def f(): return 2',explanation='unverified',diff='existing') for _ in range(99)])
        db.commit()
    payload={'snapshot_id':snapshot,'path':'a.py','corrected':'def f(): return 3','explanation':'unverified'}
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses=list(pool.map(lambda _:postgres_client.post(root+'/patches',json=payload),range(2)))
    assert sorted(r.status_code for r in responses)==[201,409]
    with storage.session() as db:
        assert db.scalar(select(func.count()).select_from(storage.Patch).where(storage.Patch.project_id==project))==100


def test_retention_removes_only_expired_credentials_and_old_terminal_work(client):
    from codepulse.maintenance import cleanup
    owner=client.get('/api/auth/me').json()['id']
    project=client.post('/api/projects',json={'name':'Retention'}).json()['id']
    snapshot=client.post('/api/projects/'+project+'/snapshots',json={'label':'keep source','files':{'a.py':'def f(): return 1'}}).json()['id']
    now=time.time()
    with storage.session() as db:
        db.add(storage.LoginSession(digest='old-session',user_id=owner,expires=now-1))
        db.add(storage.RecoveryCode(digest='old-recovery',user_id=owner,expires=now-1))
        old=storage.Job(project_id=project,snapshot_id=snapshot,state='completed',created=now-8*86400)
        running=storage.Job(project_id=project,snapshot_id=snapshot,state='running',created=now-8*86400)
        db.add_all([old,running]);db.commit();old_id,running_id=old.id,running.id
    result=cleanup(now)
    assert result['sessions']==1 and result['recovery_codes']==1 and result['jobs']==1
    with storage.session() as db:
        assert db.get(storage.Job,old_id) is None
        assert db.get(storage.Job,running_id) is not None
        assert db.get(storage.Snapshot,snapshot) is not None
    assert client.get('/api/auth/me').status_code==200


def test_ordered_upgrade_preserves_existing_accounts(client):
    engine,_=storage.database()
    owner=client.get('/api/auth/me').json()['id']
    with storage.session() as db:
        payment=storage.PaymentOrder(user_id=owner,idempotency_key='migration-history-key',
            razorpay_order_id='legacy-migration-order',plan='starter',amount_paise=19900,
            credits=300,cashfree_order_id='cf-migration-order',
            cashfree_payment_session_id='cf-migration-session',status='pending')
        db.add(payment);db.commit();payment_id=payment.id
    with engine.begin() as connection:
        connection.exec_driver_sql('DROP TABLE recovery_codes')
        connection.exec_driver_sql('ALTER TABLE patches DROP COLUMN created')
        connection.exec_driver_sql('DELETE FROM schema_version WHERE version > 1')
    storage.migrate();storage.migrate()
    assert client.get('/api/auth/me').json()['email']=='audit@example.test'
    with storage.session() as db:
        assert sorted(db.scalars(select(storage.SchemaVersion.version)))==[1,2,3,4,5,6,7,8,9,10,11,12]
        assert db.scalar(select(func.count()).select_from(storage.RecoveryCode))==0
        payment=db.get(storage.PaymentOrder,payment_id)
        assert payment.cashfree_order_id=='cf-migration-order' and payment.status=='pending'

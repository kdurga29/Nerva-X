"""Redis-dispatched, SQL-persisted work with fenced leases and process deadlines.

Run with the same environment/database as the API: python -m codepulse.worker.
Only trusted application operations run here; imported source is never imported.
"""
import json
import logging
import multiprocessing
import os
import signal
import threading
import time
import uuid
from functools import lru_cache

# Spawned worker children may import native numerical libraries. On smaller
# Windows/WSL development hosts, their detected core count can create oversized
# BLAS pools and exhaust memory before useful work starts. Keep the default
# bounded while allowing an operator-provided thread setting to take precedence.
for _thread_setting in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ.setdefault(_thread_setting, '1')

from sqlalchemy import select, update, delete, func
from codepulse.storage import WorkItem, Project, Snapshot, Job, User, session, lock_record, reserve_queue, database_url
from contextlib import nullcontext

logger = logging.getLogger('codepulse.worker')
TERMINAL = {'completed', 'failed', 'cancelled', 'timed_out'}
LEASE_SECONDS = 15


def enabled():
    return os.getenv('CODEPULSE_JOB_BACKEND') == 'redis'


def client(url=None):
    return redis_client(url or os.environ['CODEPULSE_REDIS_URL'])


@lru_cache(maxsize=4)
def redis_client(url):
    import redis
    return redis.Redis.from_url(url, decode_responses=True,
                               socket_connect_timeout=2, socket_timeout=3)


def prefix():
    import hashlib
    from sqlalchemy.engine import make_url
    identity = make_url(database_url()).render_as_string(hide_password=True)
    return 'codepulse:worker:' + hashlib.sha256(identity.encode()).hexdigest()[:16] + ':'


def enqueue(owner, project, kind, payload, seconds=180, key=None, db=None):
    client().ping()  # Fail closed before accepting a job if dispatch is unavailable.
    with session() if db is None else nullcontext(db) as db:
        reserve_queue(db)
        lock_record(db, User, owner)
        record = db.get(Project, project)
        if not record or record.owner != owner:
            raise ValueError('Project no longer exists for this account.')
        existing = db.get(WorkItem,key) if key else None
        if existing:
            if existing.owner != owner or existing.project_id != project or existing.payload != json.dumps(payload):
                raise ValueError('Job identity conflicts with existing work.')
            return existing.id
        count = db.scalar(select(func.count()).select_from(WorkItem).where(WorkItem.state.in_(['queued', 'running'])))
        own = db.scalar(select(func.count()).select_from(WorkItem).where(
            WorkItem.owner == owner, WorkItem.state.in_(['queued', 'running'])))
        if count >= 16 or own >= 2:
            raise RuntimeError('Background queue is full for this account. Cancel or finish an existing job.')
        item = WorkItem(id=key or uuid.uuid4().hex, owner=owner, project_id=project, kind=kind, payload=json.dumps(payload), timeout=seconds)
        db.add(item)
        db.commit()
        key = item.id
    # If the process dies here, reconcile() republishes the committed SQL row.
    try:
        client().zadd(prefix()+'ready', {key: time.time()})
    except Exception:
        # Accepted SQL work is authoritative. Never return a false rejection
        # after committing it; reconciliation republishes a lost wake-up.
        logger.warning('worker_dispatch_deferred id=%s', key)
    return key


def view(key, owner=None, project=None):
    with session() as db:
        item = db.get(WorkItem, key)
        if not item or (owner is not None and item.owner != owner) or (project is not None and item.project_id != project):
            return None
        return {'id': item.id, 'state': item.state, 'progress': item.progress, 'message': item.message,
                'elapsed_seconds': round((item.updated if item.state in TERMINAL else time.time())-item.created, 2),
                'result': json.loads(item.result) if item.result else None, 'error': item.error,
                'events': json.loads(item.events), 'attempts': item.attempts}


def cancel(key):
    with session() as db:
        db.execute(update(WorkItem).where(WorkItem.id == key, WorkItem.state.in_(['queued', 'running'])).values(
            state='cancelled', message='Cancelled by user. No repository source was modified.', updated=time.time()))
        db.commit()
    try:
        client().zrem(prefix()+'ready', key)
    except Exception:
        logger.warning('worker_cancel_dispatch_deferred id=%s', key)
    return view(key)


def reconcile():
    """Recover API/worker crashes and Redis restarts from the SQL outbox."""
    now = time.time()
    terminal = []
    with session() as db:
        expired = list(db.scalars(select(WorkItem).where(WorkItem.state == 'running', WorkItem.lease_until < now)))
        for item in expired:
            # A fenced old process can no longer publish. Two retries are bounded.
            failed = item.attempts >= 3
            db.execute(update(WorkItem).where(WorkItem.id == item.id, WorkItem.lease == item.lease,
                       WorkItem.lease_until < now, WorkItem.state == 'running').values(
                state='failed' if failed else 'queued', lease=None, lease_until=0,
                message='Recovered after an interrupted worker' if not failed else 'Worker retry limit reached', updated=now))
            if failed and item.kind == 'analysis':
                terminal.append(item.id)
        db.commit()
        queued = list(db.scalars(select(WorkItem.id).where(WorkItem.state == 'queued').limit(16)))
    for key in terminal:
        sync_analysis(key)
    if queued:
        client().zadd(prefix()+'ready', {key: now for key in queued}, nx=True)


def claim():
    with session() as db:
        reserve_queue(db)
        limit=max(1,min(4,int(os.getenv('CODEPULSE_MAX_ACTIVE_WORKERS','1'))))
        running=db.scalar(select(func.count()).select_from(WorkItem).where(WorkItem.state=='running',WorkItem.lease_until>time.time()))
        if running>=limit:return None
        entry = client().zpopmin(prefix()+'ready')
        if not entry:return None
        key = entry[0][0]
        lease = uuid.uuid4().hex
        changed = db.execute(update(WorkItem).where(WorkItem.id == key, WorkItem.state == 'queued').values(
            state='running', lease=lease, lease_until=time.time()+LEASE_SECONDS, updated=time.time(),
            attempts=WorkItem.attempts+1, message='Worker started')).rowcount
        db.commit()
    return (key, lease) if changed else None


def publish(key, lease, **values):
    with session() as db:
        changed = db.execute(update(WorkItem).where(WorkItem.id == key, WorkItem.lease == lease,
                            WorkItem.state == 'running', WorkItem.lease_until > time.time()).values(
                                updated=time.time(), **values)).rowcount
        db.commit()
        return bool(changed)


def run_item(key, lease):
    """A disposable child contains native parsing/encoding, killed at deadline."""
    from codepulse.investigation_control import InvestigationControl, InvestigationStopped
    from codepulse.inference import operation_scope
    with session() as db:
        item = db.get(WorkItem, key)
        if not item or item.lease != lease or item.state != 'running':
            return
        payload, kind, seconds = json.loads(item.payload), item.kind, item.timeout
        snapshot = db.get(Snapshot, payload['snapshot_id'])
        if not snapshot or snapshot.project_id != item.project_id:
            publish(key, lease, state='failed', error='Snapshot no longer exists')
            return
        files = json.loads(snapshot.files)
    if kind in {'investigation','repair','candidate'} and os.getenv('CODEPULSE_RUNTIME_PROFILE') in {'light-ai','full-ai'}:
        # Initialize FAISS's native library before cancellation monitoring starts;
        # the much larger CodeBERT encoder is still loaded only by semantic search.
        from codepulse.retrieval import initialize_semantic
        initialize_semantic(load_encoder=False)
    events = []
    control = InvestigationControl(seconds)
    def progress(stage, percent, message):
        events.append({'stage': stage, 'message': message, 'elapsed_seconds': round(time.monotonic()-control.started, 2)})
        if not publish(key, lease, progress=percent, message=message, events=json.dumps(events[-40:])):
            control.cancelled.set()
            control.check()
    control.progress = progress
    stopped = threading.Event()
    def monitor():
        while not stopped.wait(.25):
            try:
                with session() as db:
                    active = db.get(WorkItem, key)
                    if not active or active.state != 'running' or active.lease != lease or active.lease_until<=time.time():
                        control.cancelled.set()
                        return
            except Exception:
                control.cancelled.set()
                return
    observer = threading.Thread(target=monitor, daemon=True)
    observer.start()
    try:
        with operation_scope(key):
            if kind == 'investigation':
                from codepulse.workflow import investigate
                result = investigate(files, payload.get('symbol'), payload['question'], payload.get('agentic', False), control, user_id=item.owner)
            elif kind == 'analysis':
                from codepulse.jobs import explain
                from codepulse_core.engine import analyze
                progress('analysis', 20, 'Resolving source dependencies')
                with session() as db:
                    before = db.get(Snapshot, payload.get('before_id')) if payload.get('before_id') else None
                    before_files = json.loads(before.files) if before else None
                result = explain(analyze(files, changed=payload.get('symbol'), before=before_files))
                result['scope'] = snapshot.label
            elif kind == 'repair':
                from codepulse.repair import bounded_repair
                from codepulse.sandbox import require_validation
                require_validation()
                with session() as db:
                    baseline=db.get(Snapshot,payload['before_snapshot_id'])
                    if not baseline or baseline.project_id!=item.project_id:
                        raise ValueError('Baseline snapshot no longer exists.')
                    before_files=json.loads(baseline.files)
                progress('repair',10,'Establishing the real regression with unchanged tests')
                result=bounded_repair(before_files,files,payload['path'],payload['tests'],payload['instruction'],
                                      approved=True,max_attempts=payload['max_attempts'],control=control,user_id=item.owner)
            elif kind == 'candidate':
                from codepulse.local_model import candidate
                result=candidate(files,payload['path'],payload['instruction'],control=control,user_id=item.owner)
            else:
                raise ValueError('Unknown background operation')
        control.check()
        if publish(key, lease, state='completed', progress=100, message='Answer ready' if kind=='investigation' else 'Analysis complete', result=json.dumps(result)):
            sync_analysis(key)
    except InvestigationStopped as error:
        publish(key, lease, state=error.state, error=str(error), message=str(error))
    except Exception as error:
        logger.exception('work_failed id=%s category=%s', key, type(error).__name__)
        from codepulse.inference import safe_ai_error
        detail = safe_ai_error(error)
        publish(key, lease, state='failed', error=detail, message=detail[:120])
    finally:
        stopped.set()
        observer.join(timeout=1)


def sync_analysis(key):
    with session() as db:
        item = db.get(WorkItem, key)
        if item and item.kind == 'analysis':
            job = db.get(Job, json.loads(item.payload)['job_id'])
            if job and job.state != 'cancelled':
                job.state, job.progress, job.message, job.result = item.state, item.progress, item.message, item.result
                db.commit()


def child_loop(connection):
    try:
        while True:
            key,lease=connection.recv()
            run_item(key,lease)
            connection.send(key)
    except (EOFError,BrokenPipeError):
        return


def serve(stop=None):
    stop = stop or threading.Event()
    identity = uuid.uuid4().hex
    context = multiprocessing.get_context('spawn')
    process=connection=containment=None
    last_work=time.monotonic()
    last_cleanup=0
    heartbeat_logged=False
    logger.info('worker_starting backend=%s pid=%s', os.getenv('CODEPULSE_JOB_BACKEND','unset'), os.getpid())
    def dispose():
        nonlocal process,connection,containment
        if process:
            if process.is_alive():
                process.terminate()
            process.join(timeout=3)
            if process.is_alive():
                process.kill();process.join(timeout=3)
            process=None
        if connection:
            connection.close();connection=None
        if containment is not None:
            from codepulse.process_limits import release
            release(containment);containment=None
    while not stop.is_set():
        try:
            client().set(prefix()+'heartbeat:'+identity, str(time.time()), ex=10)
            if not heartbeat_logged:
                logger.info('worker_heartbeat_ready')
                heartbeat_logged=True
            reconcile()
            if time.monotonic()-last_cleanup>300:
                from codepulse.maintenance import cleanup
                cleanup();last_cleanup=time.monotonic()
            claimed = claim()
            if not claimed:
                if process and time.monotonic()-last_work>30:
                    dispose() # Release idle native mappings and retained objects.
                stop.wait(.5)
                continue
            key, lease = claimed
            with session() as db:
                seconds = db.get(WorkItem, key).timeout
            if process is None or not process.is_alive():
                dispose()
                connection,remote=context.Pipe()
                process=context.Process(target=child_loop,args=(remote,),daemon=True)
                process.start()
                remote.close()
                if os.name=='nt':
                    from codepulse.process_limits import contain
                    containment=contain(process.sentinel)
            connection.send((key,lease))
            started = time.monotonic()
            completed=False
            while process.is_alive():
                client().set(prefix()+'heartbeat:'+identity, str(time.time()), ex=10)
                state = view(key)
                if connection.poll(.25):
                    completed=connection.recv()==key
                    break
                if stop.is_set() or not state or state['state'] in {'failed','cancelled','timed_out'}:
                    break
                if time.monotonic()-started > seconds+5:
                    publish(key, lease, state='timed_out', error='Background operation reached its hard process deadline.', message='Time limit reached')
                    break
                if state['state']=='completed':
                    # The SQL commit can precede the child's completion message.
                    continue
                if not publish(key, lease, lease_until=time.time()+LEASE_SECONDS):
                    break
            last_work=time.monotonic()
            if not completed or os.getenv('CODEPULSE_RUNTIME_PROFILE')=='full-ai':
                dispose()
            if view(key) and view(key)['state'] == 'running' and not stop.is_set():
                # Process crashed; recovery retries after its lease expires.
                logger.warning('worker_child_interrupted id=%s', key)
            sync_analysis(key)
        except Exception as error:
            logger.error('worker_dispatch_unavailable category=%s', type(error).__name__)
            dispose()
            stop.wait(2)
    dispose()
    try:
        client().delete(prefix()+'heartbeat:'+identity)
    except Exception:
        pass


def healthy():
    return heartbeat_status()['healthy']


def diagnostics():
    """Return bounded, non-sensitive worker and resource facts for health checks."""
    try:
        limit = max(1, min(4, int(os.getenv('CODEPULSE_MAX_ACTIVE_WORKERS', '1'))))
    except ValueError:
        limit = 1
    result = {'enabled': enabled(), 'max_active_workers': limit, 'rss_mib': None}
    if os.name != 'nt':
        try:
            with open('/proc/self/status', encoding='ascii') as stream:
                for line in stream:
                    if line.startswith('VmRSS:'):
                        result['rss_mib'] = round(int(line.split()[1]) / 1024, 1)
                        break
        except (OSError, ValueError):
            pass
    if not enabled():
        return result
    try:
        redis = client()
        heartbeat = heartbeat_status()
        result.update({'redis': 'ok', 'queue_depth': int(redis.zcard(prefix() + 'ready')),
                       'heartbeats': heartbeat['heartbeats']})
        if heartbeat['error']:
            result.update({'redis': 'unavailable', 'redis_error': heartbeat['error']})
    except Exception as error:
        result.update({'redis': 'unavailable', 'queue_depth': None, 'heartbeats': 0,
                       'redis_error': type(error).__name__})
    return result


def heartbeat_status():
    """Return sanitized worker liveness facts for readiness diagnostics."""
    try:
        heartbeats = list(client().scan_iter(prefix()+'heartbeat:*', count=10))
        return {'healthy': bool(heartbeats), 'heartbeats': len(heartbeats), 'error': None}
    except Exception as error:
        return {'healthy': False, 'heartbeats': 0, 'error': type(error).__name__}


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(name)s %(levelname)s %(message)s')
    from codepulse.security import production,validate_production
    if production():validate_production(session)
    stop_event = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop_event.set())
    signal.signal(signal.SIGINT, lambda *_: stop_event.set())
    serve(stop_event)

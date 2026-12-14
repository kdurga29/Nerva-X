"""Bounded single-process analysis jobs. Persistent results, cooperative cancellation."""
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from codepulse.storage import Job, Snapshot, session
from sqlalchemy import update
from codepulse_core.engine import analyze

pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix='codepulse-analysis')
capacity = threading.BoundedSemaphore(16)
logger = logging.getLogger('codepulse.jobs')


def explain(result):
    for test in result['tests']:
        test['reason'] = ('Calls affected code through ' + ' → '.join(test['path']) if test['path']
                          else 'No resolved static call path; dynamic dependencies may still exist.')
        test['priority'] = 'High' if test['distance'] is not None and test['distance'] <= 2 else 'Review' if test['distance'] is not None else 'Unlinked'
    breaking = result.get('breaking_summary', {})
    result['summary'] = {'changed': len(result['changes']), 'affected': len(result['affected']),
                         'tests': len(result['tests']), 'recommended': sum(t['distance'] is not None for t in result['tests']),
                         'breaking': len(result.get('breaking_changes', [])),
                         'critical_breaking': breaking.get('critical', 0),
                         'confirmed_breaking': breaking.get('confirmed', 0),
                         'suggested_tests': len(result.get('suggested_test_scenarios', [])),
                         'untested_affected': len(result.get('untested_affected', []))}
    return result


def advance(job_id, state, progress, message, result=None):
    with session() as db:
        values = {'state': state, 'progress': progress, 'message': message}
        if result is not None:
            values['result'] = json.dumps(result)
        updated = db.execute(update(Job).where(Job.id == job_id, Job.state != 'cancelled').values(**values))
        db.commit()
        return updated.rowcount > 0


def execute(job_id, before_id, symbol):
    try:
        if not advance(job_id, 'running', 10, 'Reading stored snapshots'):
            return
        with session() as db:
            job = db.get(Job, job_id)
            if not job:
                return
            snapshot = db.get(Snapshot, job.snapshot_id)
            files = json.loads(snapshot.files)
            before = json.loads(db.get(Snapshot, before_id).files) if before_id else None
        if not advance(job_id, 'running', 35, 'Parsing functions and resolving dependencies'):
            return
        result = explain(analyze(files, changed=symbol, before=before))
        result['scope'] = snapshot.label
        if not advance(job_id, 'running', 90, 'Recording graph and test recommendations'):
            return
        advance(job_id, 'completed', 100, 'Analysis complete', result)
    except Exception:
        logger.error('analysis_failed', extra={'job_id': job_id})
        advance(job_id, 'failed', 100, 'Analysis failed. Check syntax, selected function and server logs.')
    finally:
        capacity.release()


def submit(job_id, before_id, symbol):
    pool.submit(execute, job_id, before_id, symbol)

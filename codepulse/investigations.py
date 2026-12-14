"""Bounded, owned source-investigation tasks with real cancellation and progress.

Single-process local worker, not a durable/distributed job system.
"""
import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from codepulse.investigation_control import InvestigationControl, InvestigationStopped

logger = logging.getLogger('codepulse.investigations')
pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='codepulse-investigation')
lock = threading.RLock()
tasks = {}
TERMINAL = {'completed', 'failed', 'cancelled', 'timed_out'}


class InvestigationTask:
    def __init__(self, owner, project, seconds):
        self.id = uuid.uuid4().hex
        self.owner, self.project = owner, project
        self.state, self.progress, self.message = 'queued', 0, 'Waiting for the source assistant'
        self.created = time.time()
        self.result, self.error, self.events = None, None, []
        self.control = InvestigationControl(seconds, self.update)

    def update(self, stage, percent, message):
        with lock:
            self.control.check()
            if self.state in TERMINAL:
                return
            self.progress = max(self.progress, percent)
            self.message = message
            self.events.append({'stage':stage, 'message':message, 'elapsed_seconds':round(time.monotonic()-self.control.started, 2)})
            self.events = self.events[-40:]
        # Stage/message can contain source excerpts or model-selected symbols.
        logger.info('investigation=%s progress=%s', self.id, percent)

    def view(self):
        with lock:
            return {'id':self.id, 'state':self.state, 'progress':self.progress, 'message':self.message,
                    'elapsed_seconds':round(time.monotonic()-self.control.started, 2),
                    'result':self.result, 'error':self.error, 'events':list(self.events)}


def start(owner, project, files, symbol, question, agentic, seconds=180, user_id=None):
    with lock:
        for key, task in list(tasks.items()):
            if task.state in TERMINAL and time.time()-task.created > 1800:
                del tasks[key]
        active = [task for task in tasks.values() if task.state not in TERMINAL]
        if len(active) >= 4 or any(task.owner == owner for task in active):
            raise RuntimeError('Another investigation is still running. Cancel it or wait for it to finish.')
        if len(tasks) >= 32:
            completed = next((key for key, task in tasks.items() if task.state in TERMINAL), None)
            if completed is None:
                raise RuntimeError('Source assistant is busy. Try again shortly.')
            del tasks[completed]
        task = InvestigationTask(owner, project, seconds)
        tasks[task.id] = task
    pool.submit(execute, task, files, symbol, question, agentic, user_id)
    return task


class DurableInvestigation:
    def __init__(self, key, owner, project):
        self.id, self.owner, self.project = key, owner, project

    def view(self):
        from codepulse.worker import view
        return view(self.id, self.owner, self.project)


def start_durable(owner, project, snapshot, symbol, question, agentic, seconds):
    from codepulse.worker import enqueue
    key = enqueue(owner, project, 'investigation', {'snapshot_id': snapshot, 'symbol': symbol,
                  'question': question, 'agentic': agentic}, seconds)
    return DurableInvestigation(key, owner, project)


def execute(task, files, symbol, question, agentic, user_id=None):
    try:
        from codepulse.workflow import investigate
        with lock:
            task.control.check()
            task.state = 'running'
        kwargs = {'agentic': agentic, 'control': task.control}
        import inspect
        if user_id is not None and 'user_id' in inspect.signature(investigate).parameters:
            kwargs['user_id'] = user_id
        result = investigate(files, symbol, question, **kwargs)
        with lock:
            task.control.check()
            if task.state not in TERMINAL:
                task.result = result
                task.state, task.progress = 'completed', 100
                task.message = 'Answer ready' if 'source-validated excerpts' in result['answer_mode'] else 'Source evidence ready; see the AI provider status below'
    except InvestigationStopped as error:
        with lock:
            if task.state not in TERMINAL:
                task.state, task.error, task.message = error.state, str(error), str(error)
    except ValueError as error:
        logger.warning('investigation_invalid id=%s', task.id)
        with lock:
            if task.state not in TERMINAL:
                task.state = 'failed'
                task.error = task.message = str(error)[:400]
    except Exception:
        logger.error('investigation_failed id=%s', task.id)
        with lock:
            if task.state not in TERMINAL:
                task.state = 'failed'
                task.error = task.message = 'Investigation failed. Check the selected snapshot, AI provider and server logs, then retry.'
    finally:
        # Release source references and prevent expired queued jobs from running.
        logger.info('investigation_terminal id=%s state=%s elapsed=%.3f', task.id, task.state, time.monotonic()-task.control.started)


def get(task_id, owner, project):
    from codepulse.worker import enabled, view
    if enabled():
        return DurableInvestigation(task_id, owner, project) if view(task_id, owner, project) else None
    with lock:
        task = tasks.get(task_id)
        return task if task and task.owner == owner and task.project == project else None


def cancel(task):
    if isinstance(task, DurableInvestigation):
        from codepulse.worker import cancel as cancel_durable
        return cancel_durable(task.id)
    with lock:
        if task.state not in TERMINAL:
            task.control.cancelled.set()
            task.state = 'cancelled'
            task.error = task.message = 'Investigation cancelled. Your repository was not modified.'
    return task.view()


def cancel_project(owner, project):
    """Forget even completed source-bearing local results; fence active publishers."""
    with lock:
        for key, task in list(tasks.items()):
            if task.owner == owner and task.project == project:
                task.control.cancelled.set()
                task.state = 'cancelled'
                task.result = None
                task.events.clear()
                task.error = task.message = 'Project deleted; investigation cancelled.'
                del tasks[key]


def project_guard():
    """Serialize local task admission/completion with project deletion."""
    return lock

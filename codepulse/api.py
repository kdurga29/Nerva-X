"""CodePulse API. Imported source is parsed as data, never executed on the host."""
import json
import logging
import os
import threading
import time
import uuid
import zipfile
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from codepulse.env import load_local_env

load_local_env()

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from codepulse.validation import unpack, validate, LIMIT
from codepulse.jobs import explain
from codepulse.security import production, production_origins, current_user, rate_limit, validate_production
from codepulse.routes import router
from codepulse.storage import migrate, session, Job, database_url
from codepulse_core.engine import analyze
from codepulse.parsing import index
from codepulse_core.demo import BASE, outcomes, demo_result
from codepulse_core.model import train, load_csv
from codepulse.integrations import github_archive, github_identity, GitHubRateLimitError, GitHubTemporaryError, assistant
# Native model loading belongs to disposable workers, never API import/startup.

logger = logging.getLogger('codepulse.api')
lock = threading.Lock()
model = metrics = None


@asynccontextmanager
async def lifespan(app):
    if production():
        validate_production(session)
    elif os.getenv('CODEPULSE_AUTO_MIGRATE','1')=='1' and not database_url().startswith('postgres'):
        migrate()
    from codepulse.worker import enabled, reconcile
    if enabled():
        try:
            reconcile()
        except Exception as error:
            # PostgreSQL remains authoritative; readiness will expose Redis
            # failure while the API stays available for health diagnostics.
            logger.warning('worker_reconcile_deferred category=%s', type(error).__name__)
    else:
        with session() as db:
            for job in db.scalars(select(Job).where(Job.state.in_(['running', 'queued']))):
                job.state, job.message = 'failed', 'Interrupted by server restart. Submit a new analysis.'
            db.commit()
    from codepulse.maintenance import cleanup
    await run_in_threadpool(cleanup)
    async def housekeeping():
        while True:
            await asyncio.sleep(1800)
            try:await run_in_threadpool(cleanup)
            except Exception:logger.error('retention_cleanup_unavailable')
    maintenance=asyncio.create_task(housekeeping())
    try:
        yield
    finally:
        maintenance.cancel()
        try:await maintenance
        except asyncio.CancelledError:pass


app = FastAPI(title='Nerva X', docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


class RequestBudget:
    """Bound every request before JSON decoding."""
    def __init__(self, app, seconds=30):
        self.app = app
        self.seconds = seconds
        self.readers = threading.BoundedSemaphore(2)

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        if scope['method'] in {'GET','HEAD','OPTIONS'}:
            return await self.app(scope, receive, send)
        if not self.readers.acquire(blocking=False):
            return await JSONResponse({'detail':'Upload capacity reached. Retry shortly.'},status_code=503)(scope,receive,send)
        size, messages = 0, []
        deadline = time.monotonic()+self.seconds
        try:
            while True:
                remaining=deadline-time.monotonic()
                if remaining<=0:raise TimeoutError()
                message = await asyncio.wait_for(receive(),timeout=remaining)
                if message['type'] == 'http.disconnect':return
                size += len(message.get('body', b''))
                if size > 24 * 1024 * 1024 or len(messages)>=4096:
                    return await JSONResponse({'detail': 'Request exceeds upload budget.'}, status_code=413)(scope, receive, send)
                messages.append(message)
                if not message.get('more_body'):break
        except TimeoutError:
            return await JSONResponse({'detail':'Upload time limit reached.'},status_code=408)(scope,receive,send)
        finally:
            self.readers.release()
        cursor = 0
        async def replay():
            nonlocal cursor
            if cursor < len(messages):
                result = messages[cursor]
                cursor += 1
                return result
            return await receive()
        await self.app(scope, replay, send)


app.add_middleware(RequestBudget)


@app.middleware('http')
async def protections(request, call_next):
    started = time.monotonic()
    request_id = uuid.uuid4().hex
    request.state.request_id = request_id
    try:
        if request.url.path.startswith('/api/'):
            rate_limit('request:' + (request.client.host if request.client else 'unknown'), 240, 60)
        origin = request.headers.get('origin')
        allowed = os.getenv('CODEPULSE_ALLOWED_ORIGINS', 'http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001,http://127.0.0.1:3001,http://127.0.0.1:8000,http://localhost:8000').split(',')
        if not production():
            allowed.extend(('http://localhost:3001', 'http://127.0.0.1:3001'))
        if request.method not in {'GET', 'HEAD', 'OPTIONS'} and origin and origin not in allowed:
            raise HTTPException(403, 'Request origin is not allowed.')
        if production() and request.url.path in {'/api/import', '/api/github', '/api/analyze', '/api/explain', '/api/github/refs'}:
            current_user(request)
        response = await call_next(request)
    except HTTPException as error:
        response = JSONResponse({'detail': error.detail}, status_code=error.status_code, headers=error.headers)
    except SQLAlchemyError:
        # SQLAlchemy exception strings may contain source-bearing SQL parameters.
        logger.error('database_unavailable request_id=%s', request_id)
        response = JSONResponse({'detail': 'Storage is unavailable. Contact the operator.'}, status_code=503)
    except Exception as error:
        logger.error('request_failed request_id=%s category=%s', request_id, type(error).__name__)
        response = JSONResponse({'detail': 'The server could not complete this request. Retry or contact the operator.',
                                 'request_id': request_id}, status_code=500)
    response.headers.update({'X-Request-ID': request_id, 'X-Content-Type-Options': 'nosniff',
                             'Referrer-Policy': 'same-origin', 'X-Frame-Options': 'DENY',
                             'Cache-Control': 'no-store' if request.url.path.startswith('/api/') else 'no-cache'})
    logger.info(json.dumps({'event': 'request', 'id': request_id, 'method': request.method,
                            'path': request.url.path, 'status': response.status_code,
                            'duration_ms': round((time.monotonic() - started) * 1000, 2)}))
    return response


def fixture_model():
    global model, metrics
    with lock:
        if model is None:
            model, metrics = train(load_csv((Path(__file__).resolve().parent.parent / 'demo/mutation_results.csv').read_text()))
    return model


@app.get('/api/health')
def health():
    from codepulse.worker import diagnostics
    return {'status': 'ok', 'profile':os.getenv('CODEPULSE_RUNTIME_PROFILE','custom'), 'execution': 'configured; attestation and candidate approval required' if os.getenv('CODEPULSE_SANDBOX_VALIDATED')=='1' else 'disabled', 'ranker': 'static distance baseline',
            'semantic_model': 'configured' if os.getenv('CODEPULSE_EMBEDDING_MODEL') else 'unavailable',
            'local_model': 'configured' if os.getenv('CODEPULSE_OLLAMA_MODEL') else 'unavailable',
            'worker': diagnostics()}


@app.get('/api/ready')
def ready():
    try:
        with session() as db:
            db.execute(text('SELECT 1'))
            versions=set(db.execute(text('SELECT version FROM schema_version')).scalars())
            if not {1,2,3,4,5,6,7,8,9,10,11,12}<=versions:
                logger.warning('readiness_failed dependency=database reason=migrations_missing')
                raise HTTPException(503,'Database readiness failed: migrations are required.')
    except HTTPException:
        raise
    except SQLAlchemyError:
        logger.error('readiness_failed dependency=database reason=connection_or_permission')
        raise HTTPException(503, 'Database readiness failed: connection or permission check did not pass.') from None
    if os.getenv('CODEPULSE_REDIS_URL'):
        import redis
        try:
            redis.Redis.from_url(os.environ['CODEPULSE_REDIS_URL'], socket_timeout=2).ping()
        except redis.RedisError:
            logger.error('readiness_failed dependency=redis reason=ping_failed')
            raise HTTPException(503, 'Redis readiness failed: ping did not pass.') from None
    from codepulse.worker import enabled, heartbeat_status
    if enabled():
        status = heartbeat_status()
        if not status['healthy']:
            logger.error('readiness_failed dependency=worker reason=heartbeat_missing redis_error=%s', status['error'] or 'none')
            raise HTTPException(503, 'Worker readiness failed: no live worker heartbeat was found.')
    if os.getenv('CODEPULSE_RUNTIME_PROFILE')=='full-ai':
        from codepulse.runtime_status import capabilities
        state=capabilities()
        if not all(state[name] for name in ('local_model_available','semantic_provisioned','sandbox_available')):
            raise HTTPException(503,'Full-AI profile is missing a required model, service or validated runner.')
    return {'status': 'ready', 'worker': 'healthy' if enabled() else 'disabled'}


@app.get('/api/demo')
def demo():
    result = explain(demo_result(fixture_model()))
    result.update(scope='Built-in checkout example', metrics=metrics)
    return result


@app.post('/api/demo/verify')
def verify():
    before, after, fixed = outcomes(BASE), outcomes(BASE.replace('x + y', 'x - y')), outcomes(BASE)
    return {'scope': 'Built-in trusted fixture only', 'root_cause': 'subtotal subtracts the second operand instead of adding it.',
            'patch': '- return x - y\n+ return x + y',
            'results': [{'name': k, 'before': 'failed' if before[k] else 'passed',
                         'after': 'failed' if after[k] else 'passed', 'fixed': 'failed' if fixed[k] else 'passed'} for k in sorted(before)]}


async def body(request):
    raw = await request.body()
    if len(raw) > LIMIT:
        raise HTTPException(413, 'Upload exceeds 12 MB.')
    return raw


@app.post('/api/import')
async def upload(request: Request):
    try:
        files = await run_in_threadpool(unpack,await body(request))
        symbols, _, warnings, unresolved = await run_in_threadpool(index,files)
        return {'files': files, 'symbols': sorted(symbols), 'warnings': warnings, 'unresolved': unresolved}
    except HTTPException:
        raise
    except (ValueError, UnicodeError, zipfile.BadZipFile, RuntimeError, RecursionError):
        raise HTTPException(400, 'Invalid or unsupported archive. Check paths, encoding and source limits.')


class Analysis(BaseModel):
    files: dict[str, str]
    before: dict[str, str] | None = None
    symbol: str | None = Field(default=None, max_length=1000)


@app.post('/api/analyze')
def analysis(data: Analysis):
    if production():
        raise HTTPException(409,'Use authenticated project background analysis in production.')
    try:
        validate(data.files)
        if data.before is not None:
            validate(data.before)
        result = explain(analyze(data.files, changed=data.symbol, before=data.before))
        result['scope'] = 'Imported source · static analysis'
        return result
    except (ValueError, RecursionError) as error:
        raise HTTPException(400, str(error))


class GitHubImport(BaseModel):
    url: str = Field(max_length=300)
    ref: str | None = Field(default=None, max_length=160)


@app.post('/api/github')
def github_import(data: GitHubImport, request: Request):
    try:
        repository = github_identity(data.url, data.ref)
        files = unpack(github_archive(data.url, data.ref))
        symbols, _, warnings, unresolved = index(files)
        return {'files': files, 'symbols': sorted(symbols), 'warnings': warnings, 'unresolved': unresolved,
                'repository': repository}
    except GitHubRateLimitError as error:
        raise HTTPException(429, str(error)) from None
    except GitHubTemporaryError as error:
        raise HTTPException(503, str(error)) from None
    except ValueError as error:
        logger.warning('github_import_rejected request_id=%s reason=%s',
                       getattr(request.state, 'request_id', 'unknown'), str(error))
        raise HTTPException(400, str(error)) from None
    except TimeoutError as error:
        logger.warning('github_import_timeout request_id=%s',
                       getattr(request.state, 'request_id', 'unknown'))
        raise HTTPException(504, str(error)) from None
    except Exception as error:
        logger.warning('github_import_failed request_id=%s category=%s',
                       getattr(request.state, 'request_id', 'unknown'), type(error).__name__)
        raise HTTPException(502, 'GitHub returned an unexpected response. Retry later or use a filtered ZIP import.') from None


@app.post('/api/github/refs')
def github_refs(data: GitHubImport):
    from codepulse.integrations import repository_refs
    try:
        return repository_refs(data.url)
    except GitHubRateLimitError as error:
        raise HTTPException(429, str(error)) from None
    except GitHubTemporaryError as error:
        raise HTTPException(503, str(error)) from None
    except ValueError as error:
        raise HTTPException(400, str(error)) from None
    except Exception:
        raise HTTPException(502, 'GitHub returned an unexpected response. Retry later.') from None


class Question(BaseModel):
    files: dict[str, str]
    query: str = Field(min_length=1, max_length=1000)


@app.post('/api/explain')
def explain_source(data: Question):
    if production():
        raise HTTPException(409,'Use authenticated project background investigations in production.')
    try:
        validate(data.files)
        return assistant(data.files, data.query)
    except Exception:
        raise HTTPException(503, 'Source assistant unavailable. Check AI provider configuration and server logs.')


app.include_router(router)
app.mount('/', StaticFiles(directory=Path(__file__).parent / 'web', html=True), name='web')

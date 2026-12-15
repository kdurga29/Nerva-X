"""Authenticated project workflow. Identifiers always resolve through ownership."""
import asyncio
import difflib
import json
import re
import time
import threading
import subprocess
import zipfile
import logging
import base64
import binascii
import io
import os
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select, delete, func
from sqlalchemy.exc import IntegrityError
from codepulse.storage import User, OAuthIdentity, Project, Snapshot, Job, Patch, WorkItem, PullRequestAnalysis, AccountDeletionRequest, session, lock_record, reserve_queue
from codepulse.security import current_user, rate_limit
from codepulse.validation import validate, unpack
from codepulse.parsing import index
from codepulse import jobs
from codepulse.reports import payload as report_payload, pdf_bytes, docx_bytes

router = APIRouter(prefix='/api')
verification_gate = threading.BoundedSemaphore(1)
logger = logging.getLogger('codepulse.routes')


@router.get('/capabilities')
def capabilities(user=Depends(current_user)):
    from codepulse.runtime_status import capabilities as status
    return status()


@router.get('/usage')
def usage(user=Depends(current_user)):
    from codepulse.usage import usage_snapshot
    return usage_snapshot(user.id)


@router.get('/payments/plans')
def payment_plans():
    from codepulse.payments import plans
    return plans()


@router.get('/payments/access')
def payment_access(user=Depends(current_user)):
    from codepulse.payments import access
    return access(user.id)


class PaymentOrderRequest(BaseModel):
    plan: str = Field(pattern='^(starter|pro)$')
    idempotency_key: str = Field(min_length=8, max_length=80, pattern='^[A-Za-z0-9_-]+$')


@router.post('/payments/orders')
def payment_order(data: PaymentOrderRequest, user=Depends(current_user)):
    from codepulse.payments import create_order, PaymentError
    try:
        return create_order(user.id, data.plan, data.idempotency_key)
    except PaymentError as error:
        raise HTTPException(error.status, str(error)) from None
    except Exception as error:
        logger.error('payment_order_failed user=%s category=%s', user.id, type(error).__name__)
        raise HTTPException(503, 'Payment order could not be created. Retry later.') from None


class PaymentVerifyRequest(BaseModel):
    cashfree_order_id: str = Field(min_length=8, max_length=80)


@router.post('/payments/verify')
def payment_verify(data: PaymentVerifyRequest, user=Depends(current_user)):
    from codepulse.payments import verify_payment, PaymentError
    try:
        return verify_payment(user.id, data.cashfree_order_id)
    except PaymentError as error:
        raise HTTPException(error.status, str(error)) from None
    except Exception as error:
        logger.error('payment_verify_failed user=%s category=%s', user.id, type(error).__name__)
        raise HTTPException(503, 'Payment verification could not be completed. Retry later.') from None


class PaymentCancelRequest(BaseModel):
    cashfree_order_id: str = Field(min_length=8, max_length=80)


@router.post('/payments/cancel')
def payment_cancel(data: PaymentCancelRequest, user=Depends(current_user)):
    from codepulse.payments import cancel_order, PaymentError
    try:
        return cancel_order(user.id, data.cashfree_order_id)
    except PaymentError as error:
        raise HTTPException(error.status, str(error)) from None
    except Exception as error:
        logger.error('payment_cancel_failed user=%s category=%s', user.id, type(error).__name__)
        raise HTTPException(503, 'Payment cancellation could not be recorded. Retry later.') from None


@router.get('/payments/history')
def payment_history(user=Depends(current_user)):
    from codepulse.payments import history
    return {'payments': history(user.id)}


@router.get('/payments/sandbox-balance')
def payment_sandbox_balance(user=Depends(current_user)):
    from codepulse.payments import sandbox_balance
    return sandbox_balance(user.id)


@router.post('/payments/webhook')
async def payment_webhook(request: Request):
    from codepulse.payments import handle_webhook, PaymentError
    body = await request.body()
    try:
        return handle_webhook(body, request.headers.get('x-webhook-signature'),
                              request.headers.get('x-webhook-timestamp'),
                              request.headers.get('x-idempotency-key'))
    except PaymentError as error:
        raise HTTPException(error.status, str(error)) from None
    except Exception as error:
        logger.error('payment_webhook_failed category=%s', type(error).__name__)
        raise HTTPException(503, 'Payment webhook could not be processed. Retry later.') from None


@router.post('/github/webhook')
async def github_webhook(request: Request):
    from codepulse.github_pr import receive, verify_signature
    body = await request.body()
    secret = os.getenv('CODEPULSE_GITHUB_WEBHOOK_SECRET', '')
    if not verify_signature(body, request.headers.get('x-hub-signature-256'), secret):
        raise HTTPException(401, 'GitHub webhook signature is invalid.')
    delivery = request.headers.get('x-github-delivery')
    if not delivery:
        raise HTTPException(400, 'GitHub webhook delivery ID is required.')
    try:
        return receive(delivery, request.headers.get('x-github-event', ''), json.loads(body))
    except ValueError as error:
        raise HTTPException(400, str(error)) from None


@router.get('/auth/me')
def me(user=Depends(current_user)):
    with session() as db:
        identities = list(db.scalars(select(OAuthIdentity).where(OAuthIdentity.user_id == user.id).order_by(OAuthIdentity.created)))
        identity = identities[0] if identities else None
        preferences = json.loads(user.preferences)
        return {'id': user.id, 'email': identity.email if identity and identity.email else user.email,
                'email_verified': bool(identity and identity.email_verified),
                'preferences': preferences, 'profile_picture': preferences.get('profile_picture'),
                'profile_picture_set': 'profile_picture' in preferences,
                'providers': [item.provider for item in identities],
                'password_sign_in_available': False}


class Preferences(BaseModel):
    theme: str = Field(pattern='^(light|dark|system)$')
    reduced_motion: bool = False


class ProfilePhoto(BaseModel):
    profile_picture: str | None = Field(default=None, max_length=1_400_000)


class DeletionRequest(BaseModel):
    confirmation: str = Field(min_length=6, max_length=6)
    reason: str | None = Field(default=None, max_length=2000)


@router.post('/auth/deletion-request', status_code=202)
def request_deletion(data: DeletionRequest, user=Depends(current_user)):
    if data.confirmation != 'DELETE':
        raise HTTPException(400, 'Type DELETE to confirm the account-deletion request.')
    rate_limit('deletion-request:' + user.id, 3, 86400)
    with session() as db:
        existing = db.scalar(select(AccountDeletionRequest).where(
            AccountDeletionRequest.user_id == user.id,
            AccountDeletionRequest.status == 'pending'))
        if existing:
            return {'accepted': True, 'request_id': existing.id, 'status': 'pending'}
        request = AccountDeletionRequest(user_id=user.id, email_snapshot=user.email,
                                         reason=data.reason.strip() if data.reason else None)
        db.add(request)
        db.commit()
        return {'accepted': True, 'request_id': request.id, 'status': request.status}


@router.get('/profile')
def get_profile(user=Depends(current_user)):
    with session() as db:
        stored = db.get(User, user.id)
        preferences = json.loads(stored.preferences)
        return {'profile_picture': preferences.get('profile_picture'),
                'profile_picture_set': 'profile_picture' in preferences}


@router.put('/profile')
def update_profile(data: ProfilePhoto, user=Depends(current_user)):
    picture = data.profile_picture
    if picture is not None:
        match = re.fullmatch(r'data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/]+={0,2})', picture)
        if not match:
            raise HTTPException(422, 'Upload a PNG, JPEG or WebP profile picture.')
        try:
            raw = base64.b64decode(match.group(2), validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(422, 'The profile picture is not valid image data.')
        signatures = {'png': raw.startswith(b'\x89PNG\r\n\x1a\n'),
                      'jpeg': raw.startswith(b'\xff\xd8\xff'),
                      'webp': len(raw) >= 12 and raw.startswith(b'RIFF') and raw[8:12] == b'WEBP'}
        if len(raw) > 1_000_000 or not signatures[match.group(1)]:
            raise HTTPException(422, 'Profile pictures must be valid PNG, JPEG or WebP files under 1 MB.')
    with session() as db:
        stored = db.get(User, user.id)
        preferences = json.loads(stored.preferences)
        preferences['profile_picture'] = picture
        stored.preferences = json.dumps(preferences, separators=(',', ':'))
        db.commit()
    return {'profile_picture': picture, 'profile_picture_set': True}


@router.put('/settings')
def preferences(data: Preferences, user=Depends(current_user)):
    with session() as db:
        stored = db.get(User, user.id)
        current = json.loads(stored.preferences)
        current.update(data.model_dump())
        stored.preferences = json.dumps(current, separators=(',', ':'))
        db.commit()
    return data


def owned(db, project_id, user):
    project = db.get(Project, project_id)
    if not project or project.owner != user.id:
        raise HTTPException(404, 'Project not found.')
    return project


def snapshot_for(db, project_id, snapshot_id):
    snapshot = db.get(Snapshot, snapshot_id)
    if not snapshot or snapshot.project_id != project_id:
        raise HTTPException(404, 'Snapshot not found.')
    return snapshot


class ProjectInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)


@router.post('/projects', status_code=201)
def create_project(data: ProjectInput, user=Depends(current_user)):
    with session() as db:
        lock_record(db, User, user.id)
        if db.scalar(select(func.count()).select_from(Project).where(Project.owner == user.id)) >= 20:
            raise HTTPException(409, 'Project limit reached (20).')
        project = Project(name=data.name.strip() or 'Untitled', owner=user.id)
        db.add(project)
        db.commit()
        return {'id': project.id, 'name': project.name}


@router.get('/projects')
def projects(user=Depends(current_user)):
    with session() as db:
        return [{'id': p.id, 'name': p.name, 'created': p.created} for p in db.scalars(
            select(Project).where(Project.owner == user.id).order_by(Project.created.desc()))]


@router.get('/projects/{project_id}')
def project_detail(project_id: str, user=Depends(current_user)):
    with session() as db:
        project = owned(db, project_id, user)
        snapshots = db.scalars(select(Snapshot).where(Snapshot.project_id == project_id).order_by(Snapshot.created.desc()))
        history = db.scalars(select(Job).where(Job.project_id == project_id).order_by(Job.created.desc()).limit(100))
        patches = db.scalars(select(Patch).where(Patch.project_id == project_id))
        prs = db.scalars(select(PullRequestAnalysis).where(PullRequestAnalysis.project_id == project_id).order_by(PullRequestAnalysis.created.desc()).limit(50))
        return {'id': project.id, 'name': project.name,
                'snapshots': [{'id': s.id, 'label': s.label, 'created': s.created,
                               'repository_url': s.repository_url, 'repository_full_name': s.repository_full_name,
                               'repository_ref': s.repository_ref, 'repository_sha': s.repository_sha} for s in snapshots],
                'history': [job_view(j) for j in history], 'patches': [patch_view(p) for p in patches],
                'pull_requests': [{'id': p.id, 'repository': p.repository_full_name, 'number': p.number,
                                   'title': p.title, 'head_sha': p.head_sha, 'state': p.state,
                                   'summary': json.loads(p.summary) if p.summary else None,
                                   'comment_url': p.comment_url, 'error': p.error, 'created': p.created} for p in prs]}


@router.delete('/projects/{project_id}')
def delete_project(project_id: str, user=Depends(current_user)):
    from codepulse import investigations
    with session() as db:
        lock_record(db, User, user.id)
        project = owned(db, project_id, user)
        work_ids = list(db.scalars(select(WorkItem.id).where(WorkItem.project_id == project_id)))
        # Revoke leases in the same transaction as deletion. Child monitors and
        # fenced publishers cannot write after the cascading row deletion.
        from sqlalchemy import update
        db.execute(update(WorkItem).where(WorkItem.project_id == project_id).values(
            state='cancelled', lease=None, lease_until=0, updated=time.time()))
        for job in db.scalars(select(Job).where(Job.project_id == project_id, Job.state.in_(['queued', 'running']))):
            job.state = 'cancelled'
        db.flush()
        db.delete(project)
        # Hold the local registry fence across commit and cancellation so a
        # finishing task cannot publish between the two operations.
        with investigations.project_guard():
            db.commit()
            investigations.cancel_project(user.id, project_id)
    from codepulse_core.engine import _cached_index_report
    _cached_index_report.cache_clear()
    if work_ids:
        from codepulse.worker import client, prefix
        try:
            client().zrem(prefix()+'ready', *work_ids)
        except Exception:
            # SQL is authoritative; stale wake-ups have no row and cannot run.
            logger.warning('project_dispatch_cleanup_deferred')
    return {'deleted': True, 'note': 'Logical deletion complete. Backup expiration follows operator retention policy.'}


class SnapshotInput(BaseModel):
    label: str = Field(min_length=1, max_length=160)
    files: dict[str, str]
    repository_url: str | None = Field(default=None, max_length=300)
    repository_full_name: str | None = Field(default=None, max_length=200)
    repository_ref: str | None = Field(default=None, max_length=160)
    repository_sha: str | None = Field(default=None, max_length=64)


@router.post('/projects/{project_id}/snapshots', status_code=201)
def store_snapshot(project_id: str, data: SnapshotInput, user=Depends(current_user)):
    try:
        validate(data.files)
        symbols, _, warnings, unresolved = index(data.files)
    except (ValueError, RecursionError) as error:
        raise HTTPException(400, str(error))
    with session() as db:
        lock_record(db, User, user.id)
        owned(db, project_id, user)
        import os
        # JSON is ASCII-escaped before storage, so character length equals bytes.
        used=db.scalar(select(func.coalesce(func.sum(func.length(Snapshot.files)),0)).join(
            Project,Snapshot.project_id==Project.id).where(Project.owner==user.id))
        stored_files=json.dumps(data.files)
        quota=int(os.getenv('CODEPULSE_SOURCE_QUOTA_BYTES',str(64*1024*1024)))
        if used+len(stored_files)>quota:
            raise HTTPException(409,'Source storage quota reached. Delete an unused project before importing more source.')
        if db.scalar(select(func.count()).select_from(Snapshot).where(Snapshot.project_id == project_id)) >= 20:
            raise HTTPException(409, 'Snapshot retention limit reached (20).')
        if any((data.repository_full_name, data.repository_ref, data.repository_sha)) and not data.repository_url:
            raise HTTPException(400, 'Repository metadata must come from a verified GitHub import.')
        repository_url = data.repository_url.strip().rstrip('/') if data.repository_url else None
        repository_full_name = data.repository_full_name
        repository_ref = data.repository_ref
        repository_sha = data.repository_sha
        if repository_url:
            from codepulse.integrations import github_identity, GitHubRateLimitError, GitHubTemporaryError
            try:
                identity = github_identity(repository_url, repository_ref, verify=True)
            except GitHubRateLimitError as error:
                raise HTTPException(429, str(error)) from None
            except GitHubTemporaryError as error:
                raise HTTPException(503, str(error)) from None
            except ValueError as error:
                raise HTTPException(400, str(error)) from None
            if repository_full_name and repository_full_name != identity['full_name']:
                raise HTTPException(400, 'Repository identity does not match the verified GitHub repository.')
            repository_url = identity['url']
            repository_full_name = identity['full_name']
            repository_ref = identity['ref']
            # The commit label is retained for display/history; repository
            # identity and ref are always replaced with API-derived values.
            repository_sha = data.repository_sha
            known = set(db.scalars(select(Snapshot.repository_url).where(
                Snapshot.project_id == project_id, Snapshot.repository_url.is_not(None))))
            if known and repository_url not in known:
                raise HTTPException(409, 'This project already contains a different repository. Create a separate project to prevent snapshot mixing.')
        snapshot = Snapshot(project_id=project_id, label=data.label, files=stored_files,
                            repository_url=repository_url,
                            repository_full_name=repository_full_name,
                            repository_ref=repository_ref,
                            repository_sha=repository_sha)
        db.add(snapshot)
        db.commit()
        return {'id': snapshot.id, 'label': snapshot.label, 'created': snapshot.created, 'symbols': sorted(symbols), 'warnings': warnings, 'unresolved': unresolved,
                'repository_url': snapshot.repository_url, 'repository_full_name': snapshot.repository_full_name,
                'repository_ref': snapshot.repository_ref, 'repository_sha': snapshot.repository_sha}


@router.get('/projects/{project_id}/snapshots/{snapshot_id}')
def get_snapshot(project_id: str, snapshot_id: str, user=Depends(current_user)):
    with session() as db:
        owned(db, project_id, user)
        snapshot = snapshot_for(db, project_id, snapshot_id)
        files = json.loads(snapshot.files)
        symbols, _, warnings, _ = index(files)
        return {'id': snapshot.id, 'label': snapshot.label, 'files': files, 'symbols': sorted(symbols), 'warnings': warnings,
                'repository_url': snapshot.repository_url, 'repository_full_name': snapshot.repository_full_name,
                'repository_ref': snapshot.repository_ref, 'repository_sha': snapshot.repository_sha}


class JobInput(BaseModel):
    snapshot_id: str = Field(max_length=32)
    before_id: str | None = Field(default=None, max_length=32)
    symbol: str | None = Field(default=None, max_length=1000)


def job_view(job):
    from codepulse.worker import enabled, view
    if enabled():
        with session() as db:
            from codepulse.storage import WorkItem
            work = db.scalar(select(WorkItem).where(WorkItem.id == job.id))
            if work:
                state = view(work.id)
                return state | {'snapshot_id':job.snapshot_id, 'created':job.created}
    return {'id': job.id, 'state': job.state, 'progress': job.progress, 'message': job.message,
            'snapshot_id': job.snapshot_id, 'created': job.created, 'result': json.loads(job.result) if job.result else None}


@router.post('/projects/{project_id}/jobs', status_code=202)
def start_analysis(project_id: str, data: JobInput, user=Depends(current_user)):
    rate_limit('analysis:' + user.id, 30, 3600)
    from codepulse.worker import enabled, enqueue
    durable = enabled()
    with session() as db:
        if durable:reserve_queue(db)
        lock_record(db, User, user.id)
        owned(db, project_id, user)
        snapshot = snapshot_for(db, project_id, data.snapshot_id)
        if data.before_id:
            snapshot_for(db, project_id, data.before_id)
        elif data.symbol not in index(json.loads(snapshot.files))[0]:
            raise HTTPException(400, 'Select an indexed function or a previous snapshot.')
        if not durable and not jobs.capacity.acquire(blocking=False):
            raise HTTPException(503, 'Analysis queue full. Try again shortly.')
        try:
            job = Job(project_id=project_id, snapshot_id=data.snapshot_id)
            db.add(job)
            if durable:db.flush()
            else:db.commit()
        except Exception:
            if not durable:
                jobs.capacity.release()
            raise
        if durable:
            try:
                enqueue(user.id, project_id, 'analysis', {'snapshot_id':data.snapshot_id,
                        'before_id':data.before_id, 'symbol':data.symbol, 'job_id':job.id}, 120, key=job.id, db=db)
            except Exception:
                db.rollback()
                raise HTTPException(503, 'Background queue unavailable. Retry shortly.')
        else:
            jobs.submit(job.id, data.before_id, data.symbol)
        return job_view(job)


@router.get('/projects/{project_id}/jobs/{job_id}')
def get_job(project_id: str, job_id: str, user=Depends(current_user)):
    with session() as db:
        owned(db, project_id, user)
        job = db.get(Job, job_id)
        if not job or job.project_id != project_id:
            raise HTTPException(404, 'Analysis not found.')
        return job_view(job)


@router.get('/projects/{project_id}/jobs/{job_id}/report/{format}')
def export_report(project_id: str, job_id: str, format: str, user=Depends(current_user)):
    if format not in {'pdf', 'docx'}:
        raise HTTPException(404, 'Report format not supported.')
    with session() as db:
        project = owned(db, project_id, user)
        job = db.get(Job, job_id)
        if not job or job.project_id != project_id or not job.result:
            raise HTTPException(409, 'A completed analysis is required before exporting a report.')
        snapshot = snapshot_for(db, project_id, job.snapshot_id)
        data = report_payload(json.loads(job.result), json.loads(snapshot.files),
                              project_name=project.name, snapshot_label=snapshot.label,
                              job_state=job.state)
    try:
        if format == 'pdf':
            body, media, suffix = pdf_bytes(data), 'application/pdf', 'pdf'
        else:
            body, media, suffix = docx_bytes(data), 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'docx'
    except ImportError:
        raise HTTPException(503, 'Report export dependencies are unavailable.') from None
    return StreamingResponse(io.BytesIO(body), media_type=media,
                             headers={'Content-Disposition': f'attachment; filename="codepulse-analysis.{suffix}"'})


@router.get('/projects/{project_id}/reports/latest/{format}')
def export_latest_report(project_id: str, format: str, user=Depends(current_user)):
    if format not in {'pdf', 'docx'}:
        raise HTTPException(404, 'Report format not supported.')
    with session() as db:
        project = owned(db, project_id, user)
        job = db.scalar(select(Job).where(Job.project_id == project_id, Job.result.is_not(None)).order_by(Job.created.desc()))
        if not job:
            raise HTTPException(409, 'A completed analysis is required before exporting a report.')
        snapshot = snapshot_for(db, project_id, job.snapshot_id)
        data = report_payload(json.loads(job.result), json.loads(snapshot.files), project_name=project.name,
                              snapshot_label=snapshot.label, job_state=job.state)
    try:
        if format == 'pdf':
            body, media, suffix = pdf_bytes(data), 'application/pdf', 'pdf'
        else:
            body, media, suffix = docx_bytes(data), 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'docx'
    except ImportError:
        raise HTTPException(503, 'Report export dependencies are unavailable.') from None
    return StreamingResponse(io.BytesIO(body), media_type=media,
                             headers={'Content-Disposition': f'attachment; filename="codepulse-analysis.{suffix}"'})


@router.post('/projects/{project_id}/jobs/{job_id}/cancel')
def cancel(project_id: str, job_id: str, user=Depends(current_user)):
    with session() as db:
        owned(db, project_id, user)
        job = db.get(Job, job_id)
        if not job or job.project_id != project_id:
            raise HTTPException(404, 'Analysis not found.')
        if job.state in {'queued', 'running'}:
            from codepulse.worker import enabled, cancel as cancel_work
            if enabled():
                cancel_work(job.id)
            job.state, job.message = 'cancelled', 'Cancelled by user'
            db.commit()
        return job_view(job)


@router.get('/projects/{project_id}/jobs/{job_id}/events')
async def events(project_id: str, job_id: str, user=Depends(current_user)):
    await run_in_threadpool(get_job, project_id, job_id, user)
    async def stream():
        last = None
        for _ in range(240):
            # Re-check ownership and job existence for every event.
            try:
                state = await run_in_threadpool(get_job, project_id, job_id, user)
            except Exception:
                logger.warning('analysis_stream_unavailable')
                # Named error invokes EventSource.onerror: close and fall back
                # to authenticated polling, never invent a persisted job state.
                yield 'event: error\ndata: {"detail":"Status stream unavailable. Retry status polling.","retryable":true}\n\n'
                return
            encoded = json.dumps(state)
            if encoded != last:
                yield 'data: ' + encoded + '\n\n'
                last = encoded
            if state['state'] in {'completed', 'failed', 'cancelled', 'timed_out'}:
                return
            await asyncio.sleep(.5)
        yield 'event: error\ndata: {"detail":"Stream time budget reached; poll for status.","retryable":true}\n\n'
    return StreamingResponse(stream(), media_type='text/event-stream', headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


class PatchInput(BaseModel):
    snapshot_id: str = Field(max_length=32)
    path: str = Field(max_length=500)
    corrected: str = Field(max_length=500000)
    explanation: str = Field(min_length=1, max_length=5000)


class InvestigationInput(BaseModel):
    snapshot_id: str = Field(max_length=32)
    symbol: str | None = Field(default=None, max_length=1000)
    question: str = Field(min_length=1, max_length=1000)
    agentic: bool = False
    timeout_seconds: int = Field(default=180, ge=5, le=180)


@router.post('/projects/{project_id}/investigate')
def investigate(project_id: str, data: InvestigationInput, user=Depends(current_user)):
    from codepulse.security import production
    if production():
        raise HTTPException(409,'Use the durable investigations endpoint in production.')
    from codepulse.workflow import investigate as run
    rate_limit('investigate:' + user.id, 10, 3600)
    with session() as db:
        owned(db, project_id, user)
        snapshot = snapshot_for(db, project_id, data.snapshot_id)
        files = json.loads(snapshot.files)
    try:
        return run(files, data.symbol, data.question, agentic=data.agentic, user_id=user.id)
    except ValueError as error:
        raise HTTPException(400, str(error))
    except Exception as error:
        from codepulse.inference import safe_ai_error
        raise HTTPException(503, 'AI investigation failed: ' + safe_ai_error(error))


@router.post('/projects/{project_id}/investigations', status_code=202)
def start_investigation(project_id: str, data: InvestigationInput, user=Depends(current_user)):
    from codepulse import investigations
    rate_limit('investigate:' + user.id, 10, 3600)
    with session() as db:
        owned(db, project_id, user)
        snapshot = snapshot_for(db, project_id, data.snapshot_id)
        files = json.loads(snapshot.files)
    if data.symbol and data.symbol not in index(files)[0]:
        raise HTTPException(400, 'Choose an indexed function or select the entire repository.')
    try:
        from codepulse.worker import enabled
        if enabled():
            return investigations.start_durable(user.id, project_id, snapshot.id, data.symbol or None,
                        data.question, data.agentic, data.timeout_seconds).view()
        # Serialize registration with deletion; a previously read snapshot alone
        # must not authorize a task after its project was deleted.
        with session() as db:
            lock_record(db, User, user.id)
            owned(db, project_id, user)
            snapshot_for(db, project_id, data.snapshot_id)
            with investigations.project_guard():
                return investigations.start(user.id, project_id, files, data.symbol or None, data.question,
                                            data.agentic, data.timeout_seconds, user_id=user.id).view()
    except RuntimeError as error:
        raise HTTPException(409, str(error))


def owned_investigation(project_id, investigation_id, user):
    from codepulse import investigations
    with session() as db:
        owned(db, project_id, user)
    task = investigations.get(investigation_id, user.id, project_id)
    if not task:
        raise HTTPException(404, 'Investigation not found for this project and account.')
    return task


@router.get('/projects/{project_id}/investigations/{investigation_id}')
def get_investigation(project_id: str, investigation_id: str, user=Depends(current_user)):
    return owned_investigation(project_id, investigation_id, user).view()


@router.post('/projects/{project_id}/investigations/{investigation_id}/cancel')
def cancel_investigation(project_id: str, investigation_id: str, user=Depends(current_user)):
    from codepulse import investigations
    return investigations.cancel(owned_investigation(project_id, investigation_id, user))


@router.get('/projects/{project_id}/investigations/{investigation_id}/events')
async def investigation_events(project_id: str, investigation_id: str, user=Depends(current_user)):
    await run_in_threadpool(owned_investigation, project_id, investigation_id, user)
    async def stream():
        last = None
        for _ in range(420):
            try:
                task = await run_in_threadpool(owned_investigation, project_id, investigation_id, user)
                state = await run_in_threadpool(task.view)
            except Exception:
                logger.warning('investigation_stream_unavailable')
                yield 'event: error\ndata: {"detail":"Status stream unavailable. Retry status polling.","retryable":true}\n\n'
                return
            encoded = json.dumps(state)
            if encoded != last:
                yield 'data: ' + encoded + '\n\n'
                last = encoded
            if state['state'] in {'completed','failed','cancelled','timed_out'}:
                return
            await asyncio.sleep(.5)
    return StreamingResponse(stream(), media_type='text/event-stream', headers={'Cache-Control':'no-cache','X-Accel-Buffering':'no'})


def patch_view(p):
    return {'id': p.id, 'snapshot_id': p.snapshot_id, 'path': p.path, 'original': p.original, 'corrected': p.corrected,
            'explanation': p.explanation, 'diff': p.diff, 'state': p.state,
            'verification': json.loads(p.verification) if p.verification else None,
            'verified': bool(p.state!='rejected' and p.verification and json.loads(p.verification).get('verified')),
            'experimental':True, 'verification_required':True}


class GeneratePatchInput(BaseModel):
    snapshot_id: str = Field(max_length=32)
    path: str = Field(max_length=500)
    instruction: str = Field(min_length=1, max_length=5000)


@router.post('/projects/{project_id}/patches/generate', status_code=201)
def generate_patch(project_id: str, data: GeneratePatchInput, user=Depends(current_user)):
    from codepulse.local_model import candidate
    rate_limit('generate:' + user.id, 10, 3600)
    with session() as db:
        owned(db, project_id, user)
        snapshot = snapshot_for(db, project_id, data.snapshot_id)
        files = json.loads(snapshot.files)
    if data.path not in files:
        raise HTTPException(404, 'Source file not found.')
    try:
        from codepulse.worker import enabled,enqueue,view
        if enabled():
            key=enqueue(user.id,project_id,'candidate',data.model_dump(),180)
            deadline=time.monotonic()+190
            while time.monotonic()<deadline:
                state=view(key,user.id,project_id)
                if not state or state['state'] in {'failed','cancelled','timed_out'}:
                    raise RuntimeError((state or {}).get('error') or 'Candidate background operation did not complete.')
                if state['state']=='completed':break
                time.sleep(.25)
            else:
                from codepulse.worker import cancel
                cancel(key)
                raise RuntimeError('Candidate request timed out.')
            result=state['result']
        else:
            result = candidate(files, data.path, data.instruction, user_id=user.id)
        created = propose_patch(project_id, PatchInput(snapshot_id=data.snapshot_id, path=data.path,
                             corrected=result['corrected'], explanation=result['explanation']), user)
        with session() as db:
            patch=db.get(Patch,created['id'])
            patch.verification=json.dumps({'verified':False,'generation':result['generation']})
            db.commit()
            return patch_view(patch)
    except (RuntimeError, ValueError) as error:
        from codepulse.inference import safe_ai_error
        detail = safe_ai_error(error)
        status = 422 if 'validation' in detail.lower() else 503
        raise HTTPException(status, 'AI patch generation failed: ' + detail)


class RepairInput(GeneratePatchInput):
    before_snapshot_id: str = Field(max_length=32)
    tests: list[str] = Field(min_length=1,max_length=20)
    approved: bool = False
    max_attempts: int = Field(default=2,ge=1,le=2)


@router.post('/projects/{project_id}/repairs',status_code=202)
def repair(project_id: str, data: RepairInput, user=Depends(current_user)):
    if not data.approved:
        raise HTTPException(409,'Explicit approval for bounded isolated verification is required.')
    rate_limit('repair:'+user.id,3,3600)
    with session() as db:
        owned(db,project_id,user)
        before=json.loads(snapshot_for(db,project_id,data.before_snapshot_id).files)
        changed=json.loads(snapshot_for(db,project_id,data.snapshot_id).files)
    if data.path not in changed or data.before_snapshot_id==data.snapshot_id:
        raise HTTPException(400,'Select source and a distinct baseline snapshot.')
    try:
        from codepulse.sandbox import require_validation
        require_validation()
        from codepulse.worker import enabled, enqueue, view
        if not enabled():
            raise HTTPException(503,'Experimental iterative repair requires a durable background worker.')
        # Validate inventory before accepting any job or spending inference time.
        if any(test not in before or test not in changed or before[test]!=changed[test] for test in data.tests):
            raise ValueError('Use the same unchanged selected tests for all three revisions.')
        key=enqueue(user.id,project_id,'repair',data.model_dump(),600)
        return view(key,user.id,project_id)
    except ValueError as error:
        raise HTTPException(400,str(error))
    except (RuntimeError,OSError):
        raise HTTPException(503,'Experimental repair could not complete; no verified correction was recorded.')


@router.get('/projects/{project_id}/repairs/{repair_id}')
def repair_status(project_id: str,repair_id: str,user=Depends(current_user)):
    return owned_investigation(project_id,repair_id,user).view()


@router.post('/projects/{project_id}/patches', status_code=201)
def propose_patch(project_id: str, data: PatchInput, user=Depends(current_user)):
    with session() as db:
        lock_record(db, User, user.id)
        owned(db, project_id, user)
        if db.scalar(select(func.count()).select_from(Patch).where(Patch.project_id==project_id))>=100:
            raise HTTPException(409,'Candidate retention limit reached (100 per project).')
        snapshot = snapshot_for(db, project_id, data.snapshot_id)
        original = json.loads(snapshot.files).get(data.path)
        if original is None:
            raise HTTPException(404, 'Source file not found.')
        if original == data.corrected:
            raise HTTPException(400, 'The candidate does not change the file.')
        validate({data.path: data.corrected})
        diff_lines = difflib.unified_diff(original.splitlines(True), data.corrected.splitlines(True),
                                          fromfile='a/' + data.path, tofile='b/' + data.path)
        diff = ''.join(line if line.endswith('\n') else line + '\n\\ No newline at end of file\n'
                       for line in diff_lines)
        patch = Patch(project_id=project_id, snapshot_id=snapshot.id, path=data.path, original=original,
                      corrected=data.corrected, explanation=data.explanation, diff=diff)
        db.add(patch)
        db.commit()
        return patch_view(patch)


class Decision(BaseModel):
    decision: str = Field(pattern='^(approved|rejected)$')


@router.post('/projects/{project_id}/patches/{patch_id}/decision')
def decide(project_id: str, patch_id: str, data: Decision, user=Depends(current_user)):
    with session() as db:
        owned(db, project_id, user)
        patch = db.get(Patch, patch_id)
        if not patch or patch.project_id != project_id:
            raise HTTPException(404, 'Patch not found.')
        patch.state = data.decision
        db.commit()
        return patch_view(patch)


class VerificationInput(BaseModel):
    before_snapshot_id: str | None = Field(default=None,max_length=32)
    tests: list[str] | None = Field(default=None,min_length=1,max_length=200)


@router.post('/projects/{project_id}/patches/{patch_id}/verify')
def verify_patch(project_id: str, patch_id: str, data: VerificationInput | None = None, user=Depends(current_user)):
    with session() as db:
        owned(db, project_id, user)
        patch = db.get(Patch, patch_id)
        if not patch or patch.project_id != project_id:
            raise HTTPException(404, 'Patch not found.')
        if patch.state != 'approved':
            raise HTTPException(409, 'Approve the candidate before requesting verification.')
        from codepulse.sandbox import require_validation
        try:
            require_validation()
        except RuntimeError:
            raise HTTPException(503,'Imported execution is disabled: no current attestation for the configured Docker runtime.')
        snapshot=snapshot_for(db,project_id,patch.snapshot_id)
        if data and data.before_snapshot_id:
            baseline=snapshot_for(db,project_id,data.before_snapshot_id)
        else:
            baseline=db.scalar(select(Snapshot).where(Snapshot.project_id==project_id,Snapshot.id!=snapshot.id,
                    Snapshot.created<=snapshot.created).order_by(Snapshot.created.desc()).limit(1))
        if baseline is None or baseline.id==snapshot.id:
            raise HTTPException(400,'Select a distinct baseline snapshot before verifying a regression.')
        before,changed=json.loads(baseline.files),json.loads(snapshot.files)
        symbols,_,_,_=index(changed)
        tests=data.tests if data and data.tests else sorted({s['file'] for s in symbols.values() if s['test']})
        path,corrected,patch_snapshot_id=patch.path,patch.corrected,patch.snapshot_id
        provenance=(json.loads(patch.verification) if patch.verification else {}).get('generation')
        baseline_id=baseline.id
    if not verification_gate.acquire(blocking=False):
        raise HTTPException(503,'Another local verification is running. Retry when it finishes.')
    try:
        rate_limit('verify:'+user.id,10,3600)
        from codepulse.verification import verify_candidate
        report=verify_candidate(before,changed,path,corrected,tests,approved=True)
        report.update(baseline_snapshot_id=baseline_id,changed_snapshot_id=patch_snapshot_id,generation=provenance)
        with session() as db:
            owned(db,project_id,user)
            patch=db.get(Patch,patch_id)
            if not patch or patch.state!='approved' or patch.corrected!=corrected or patch.snapshot_id!=patch_snapshot_id:
                raise HTTPException(409,'Candidate changed during verification; results were not applied.')
            patch.verification=json.dumps(report)
            db.commit()
            return patch_view(patch)
    except ValueError as error:
        raise HTTPException(400,str(error))
    except (RuntimeError,OSError,subprocess.SubprocessError):
        raise HTTPException(503,'Isolated verification could not complete. No successful verification was recorded.')
    finally:
        verification_gate.release()

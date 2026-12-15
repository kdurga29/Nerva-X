"""Static pull-request analysis for the GitHub App webhook path.

PR source is downloaded and parsed as data only. This module never executes
repository code or installs dependencies.
"""
import hashlib
import hmac
import json
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError

from codepulse.integrations import GitHubApiError, github_api_json, github_app_token, github_archive
from codepulse.storage import Project, PullRequestAnalysis, Snapshot, GithubWebhookDelivery, session
from codepulse.validation import unpack
from codepulse_core.engine import analyze
from codepulse.jobs import explain

logger = logging.getLogger('codepulse.github_pr')
pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='codepulse-github-pr')
lock = threading.Lock()
STALE_RETRY_SECONDS = 15 * 60
MAX_PR_ATTEMPTS = 3
PR_QUEUE_LIMIT = 8
PR_RETRY_COOLDOWN_SECONDS = 60
PR_ANALYSIS_TTL_SECONDS = 7 * 24 * 60 * 60


def verify_signature(body, signature, secret):
    if not signature or not signature.startswith('sha256=') or not secret:
        return False
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(signature[7:], digest)


def _token(installation_id):
    return github_app_token(installation_id) or os.getenv('CODEPULSE_GITHUB_TOKEN', '').strip() or None


def _comment(result, repository, number, title, analysis_id, token):
    marker = f'<!-- codepulse-pr-analysis:{analysis_id} -->'
    summary = result.get('summary', {})
    lines = [marker, '## Nerva X static pull request analysis', '',
             f'**{title or "Pull request"}** · `{repository}#{number}`', '',
             f"Changed functions: **{summary.get('changed', 0)}** · Affected functions: **{summary.get('affected', 0)}** · Recommended tests: **{summary.get('recommended', 0)}**", '']
    changes = list(result.get('changes', {}).keys())[:12]
    lines.append('### Changed functions')
    lines.extend(f'- `{name}`' for name in changes) if changes else lines.append('- None resolved by the static engine.')
    lines.extend(['', '### Potential impact and tests'])
    for item in result.get('affected', [])[:8]:
        path = ' → '.join(item.get('path') or []) or 'No resolved static path'
        lines.append(f"- `{item.get('id', 'unknown')}` ({item.get('file', 'unknown')}:{item.get('line', '?')}) — {path}")
    if not result.get('affected'):
        lines.append('- No affected callers were resolved; dynamic dependencies may still exist.')
    findings = result.get('breaking_changes', [])
    lines.extend(['', '### Breaking changes'])
    if findings:
        for item in findings[:12]:
            lines.append(f"- **{item.get('severity', 'Low')}** `{item.get('symbol', 'unknown')}` — {item.get('reason', '')} ({item.get('status', 'potential')}, confidence {item.get('confidence', 'low')}; {item.get('file', 'unknown')}:{item.get('line', '?')})")
    else:
        lines.append('- No deterministic breaking changes were confirmed.')
    for item in result.get('tests', [])[:8]:
        lines.append(f"- Existing test `{item.get('id', 'unknown')}` — {item.get('reason', 'Review the recommended test.')} ({item.get('mapping_kind', 'unmapped')} mapping; {item.get('confidence', 'low')} confidence; not executed)")
    for item in result.get('suggested_test_scenarios', [])[:8]:
        lines.append(f"- Suggested scenario — {item.get('scenario', item.get('reason', 'Review the scenario.'))} ({item.get('status', 'potential')}; not executed)")
    for item in result.get('untested_affected', [])[:8]:
        lines.append(f"- Untested affected function `{item.get('id', 'unknown')}` — {item.get('reason', 'No mapped existing test.')}")
    lines.extend(['', '> This is static analysis of changed source. Nerva X did not execute repository code.',
                  '> Review exact source and test evidence before merging.', ''])
    body = {'body': '\n'.join(lines)}
    comments_url = f'https://api.github.com/repos/{repository}/issues/{int(number)}/comments'
    try:
        comments = github_api_json(comments_url + '?per_page=100', token=token, limit=2_000_000, stage='comment_list')
        for existing in comments if isinstance(comments, list) else []:
            if marker in str(existing.get('body', '')):
                return existing.get('html_url')
        created = github_api_json(comments_url, method='POST', token=token, payload=body, limit=200000, stage='comment_create')
        return created.get('html_url')
    except Exception as error:
        if isinstance(error, GitHubApiError):
            logger.warning('github_pr_comment_failed repo=%s number=%s stage=%s status=%s request_id=%s',
                           repository, number, error.stage, error.status, error.request_id)
        else:
            logger.warning('github_pr_comment_failed repo=%s number=%s stage=comment status=unknown request_id=unknown type=%s',
                           repository, number, type(error).__name__)
        return None


def _run(analysis_id, repository, number, title, base_sha, head_sha, installation_id):
    token = _token(installation_id)
    try:
        with session() as db:
            record = db.get(PullRequestAnalysis, analysis_id)
            if not record or (record.state == 'completed' and record.comment_url):
                return
            now = time.time()
            if not record.expires:
                record.expires = now + PR_ANALYSIS_TTL_SECONDS
            if now >= record.expires or record.attempts >= MAX_PR_ATTEMPTS:
                record.state, record.error, record.updated = 'expired', 'Analysis retry window expired.', now
                db.commit()
                return
            record.state, record.attempts, record.updated = 'running', record.attempts + 1, now
            db.commit()
        if not token:
            raise RuntimeError('GitHub App installation credentials are not configured.')
        base = unpack(github_archive(f'https://github.com/{repository}', base_sha, token=token))
        head = unpack(github_archive(f'https://github.com/{repository}', head_sha, token=token))
        result = explain(analyze(head, before=base))
        result['scope'] = f'{repository}#{number}'
        summary = json.dumps(result.get('summary', {}), separators=(',', ':'))
        comment_url = _comment(result, repository, number, title, analysis_id, token)
        with session() as db:
            record = db.get(PullRequestAnalysis, analysis_id)
            if record:
                record.state, record.result, record.summary = 'completed', json.dumps(result), summary
                record.comment_url, record.next_retry, record.updated = comment_url, time.time() + PR_RETRY_COOLDOWN_SECONDS, time.time()
                db.commit()
    except Exception as error:
        logger.warning('github_pr_analysis_failed repo=%s number=%s type=%s', repository, number, type(error).__name__)
        with session() as db:
            record = db.get(PullRequestAnalysis, analysis_id)
            if record:
                now = time.time()
                expired = record.expires and now >= record.expires
                record.state = 'expired' if expired or record.attempts >= MAX_PR_ATTEMPTS else 'failed'
                record.error = ('Analysis retry window expired.' if record.state == 'expired' else
                                f'{type(error).__name__} during PR analysis.')
                record.next_retry, record.updated = now + PR_RETRY_COOLDOWN_SECONDS, now
                db.commit()


def receive(delivery_id, event, payload):
    action = payload.get('action')
    if event != 'pull_request' or action not in {'opened', 'reopened', 'synchronize'}:
        return {'accepted': False, 'reason': 'event_not_supported'}
    repository = payload.get('repository') or {}
    pull = payload.get('pull_request') or {}
    full_name = repository.get('full_name')
    number = payload.get('number')
    base_sha = ((pull.get('base') or {}).get('sha'))
    head = pull.get('head') or {}
    head_sha = head.get('sha')
    if not isinstance(full_name, str) or not isinstance(number, int) or not base_sha or not head_sha:
        raise ValueError('GitHub pull request payload is incomplete.')
    with session() as db:
        delivery = db.get(GithubWebhookDelivery, delivery_id)
        if delivery:
            return {'accepted': True, 'duplicate': True}
        db.add(GithubWebhookDelivery(delivery_id=delivery_id, event=event, status='received'))
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            return {'accepted': True, 'duplicate': True}
        project = db.scalar(select(Project).join(Snapshot, Snapshot.project_id == Project.id).where(
            Snapshot.repository_full_name == full_name).order_by(Snapshot.created.desc()))
        if not project:
            db.commit()
            return {'accepted': False, 'reason': 'repository_not_connected'}
        record = db.scalar(select(PullRequestAnalysis).where(
            PullRequestAnalysis.repository_full_name == full_name,
            PullRequestAnalysis.number == number, PullRequestAnalysis.head_sha == head_sha))
        if record:
            now = time.time()
            if not record.expires:
                record.expires = now + PR_ANALYSIS_TTL_SECONDS
            db.commit()
            retryable = (record.state in {'queued', 'failed', 'completed'} and not record.comment_url and
                         record.attempts < MAX_PR_ATTEMPTS and now >= record.next_retry and now < record.expires)
            stale = (record.state == 'running' and not record.comment_url and
                     now - record.updated >= STALE_RETRY_SECONDS and record.attempts < MAX_PR_ATTEMPTS and now < record.expires)
            if retryable or stale:
                if stale:
                    record.state = 'failed'
                    record.error = 'Previous analysis worker attempt expired before comment publication.'
                    record.updated = time.time()
                    db.commit()
                pending = db.scalar(select(func.count()).select_from(PullRequestAnalysis).where(
                    PullRequestAnalysis.state.in_(['queued', 'running'])))
                if pending < PR_QUEUE_LIMIT:
                    logger.info('github_pr_retry_scheduled repo=%s number=%s state=%s stale=%s',
                                full_name, number, record.state, stale)
                    pool.submit(_run, record.id, full_name, number, record.title, base_sha, head_sha,
                                (repository.get('installation') or {}).get('id') or payload.get('installation', {}).get('id'))
                else:
                    record.next_retry = now + PR_RETRY_COOLDOWN_SECONDS
                    db.commit()
            return {'accepted': True, 'duplicate': True, 'analysis_id': record.id}
        pending = db.scalar(select(func.count()).select_from(PullRequestAnalysis).where(
            PullRequestAnalysis.state.in_(['queued', 'running'])))
        now = time.time()
        record = PullRequestAnalysis(project_id=project.id, repository_full_name=full_name, number=number,
                                     title=str(pull.get('title') or '')[:300], action=action,
                                     base_sha=base_sha, head_sha=head_sha,
                                     expires=now + PR_ANALYSIS_TTL_SECONDS,
                                     next_retry=now if pending < PR_QUEUE_LIMIT else now + PR_RETRY_COOLDOWN_SECONDS)
        db.add(record)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            existing = db.scalar(select(PullRequestAnalysis).where(
                PullRequestAnalysis.repository_full_name == full_name,
                PullRequestAnalysis.number == number, PullRequestAnalysis.head_sha == head_sha))
            return {'accepted': True, 'duplicate': True, 'analysis_id': existing.id if existing else None}
        analysis_id = record.id
        db.commit()
    if pending < PR_QUEUE_LIMIT:
        pool.submit(_run, analysis_id, full_name, number, str(pull.get('title') or ''), base_sha, head_sha,
                    (repository.get('installation') or {}).get('id') or payload.get('installation', {}).get('id'))
    return {'accepted': True, 'analysis_id': analysis_id}

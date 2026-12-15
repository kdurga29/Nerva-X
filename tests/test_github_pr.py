import hashlib
import hmac
import json
import pytest
from fastapi.testclient import TestClient

from auth_test import sign_in
from auth_test import install_auth_claims
from codepulse.api import app
from codepulse import security, storage


@pytest.fixture
def client(tmp_path, monkeypatch):
    install_auth_claims(monkeypatch)
    monkeypatch.setenv('CODEPULSE_DATABASE_URL', 'sqlite:///' + str(tmp_path / 'test.db'))
    monkeypatch.delenv('CODEPULSE_ENV', raising=False)
    monkeypatch.delenv('CODEPULSE_REDIS_URL', raising=False)
    storage.database.cache_clear()
    security._buckets.clear()
    with TestClient(app) as test_client:
        yield test_client
    storage.database()[0].dispose()
    storage.database.cache_clear()


def test_github_webhook_verifies_and_deduplicates(client, monkeypatch):
    monkeypatch.setattr('codepulse.integrations.github_identity', lambda url, ref=None, verify=False: {
        'url': 'https://github.com/acme/demo', 'full_name': 'acme/demo', 'ref': ref or 'main',
        'default_branch': 'main', 'repository_id': '1'})
    sign_in(client, 'pr@example.com')
    project = client.post('/api/projects', json={'name': 'PR project'}).json()['id']
    root = '/api/projects/' + project
    assert client.post(root + '/snapshots', json={
        'label': 'main', 'files': {'app.py': 'def run(): return 1'},
        'repository_url': 'https://github.com/acme/demo',
        'repository_full_name': 'acme/demo', 'repository_ref': 'main'}).status_code == 201
    monkeypatch.setattr('codepulse.github_pr.pool.submit', lambda *args: None)
    payload = {'action': 'opened', 'number': 7,
               'repository': {'full_name': 'acme/demo'},
               'pull_request': {'title': 'Change run',
                                'base': {'sha': 'base-sha'}, 'head': {'sha': 'head-sha'}}}
    body = json.dumps(payload).encode()
    signature = 'sha256=' + hmac.new(b'test-secret', body, hashlib.sha256).hexdigest()
    headers = {'x-hub-signature-256': signature, 'x-github-delivery': 'delivery-1',
               'x-github-event': 'pull_request'}
    monkeypatch.setenv('CODEPULSE_GITHUB_WEBHOOK_SECRET', 'test-secret')
    response = client.post('/api/github/webhook', content=body, headers=headers)
    assert response.status_code == 200 and response.json()['accepted']
    duplicate = client.post('/api/github/webhook', content=body, headers=headers)
    assert duplicate.json()['duplicate'] is True
    with storage.session() as db:
        assert db.query(storage.PullRequestAnalysis).count() == 1
        assert db.query(storage.GithubWebhookDelivery).count() == 1


def test_github_webhook_rejects_invalid_signature(client, monkeypatch):
    monkeypatch.setenv('CODEPULSE_GITHUB_WEBHOOK_SECRET', 'test-secret')
    response = client.post('/api/github/webhook', content=b'{}', headers={
        'x-hub-signature-256': 'sha256=invalid', 'x-github-delivery': 'delivery-b',
        'x-github-event': 'pull_request'})
    assert response.status_code == 401


def test_pr_comment_logs_sanitized_github_failure_and_is_retryable(monkeypatch, caplog):
    from codepulse.github_pr import _comment
    from codepulse.integrations import GitHubApiError

    calls = []
    def fake_api(url, **kwargs):
        calls.append((url, kwargs.get('stage')))
        if kwargs.get('stage') == 'comment_list':
            return []
        raise GitHubApiError(403, 'Resource not accessible by integration', 'req-sanitized', 'comment_create')

    monkeypatch.setattr('codepulse.github_pr.github_api_json', fake_api)
    with caplog.at_level('WARNING', logger='codepulse.github_pr'):
        assert _comment({'summary': {}}, 'acme/demo', 7, 'Change', 'analysis-1', 'installation-token') is None
    assert calls == [
        ('https://api.github.com/repos/acme/demo/issues/7/comments?per_page=100', 'comment_list'),
        ('https://api.github.com/repos/acme/demo/issues/7/comments', 'comment_create'),
    ]
    message = caplog.records[-1].message
    assert 'stage=comment_create' in message and 'status=403' in message and 'request_id=req-sanitized' in message
    assert 'installation-token' not in message
    assert 'Resource not accessible by integration' not in message


def test_completed_analysis_without_comment_is_reprocessed(client, monkeypatch):
    from codepulse.github_pr import _run

    sign_in(client, 'pr-retry@example.com')
    project = client.post('/api/projects', json={'name': 'Retry project'}).json()['id']
    with storage.session() as db:
        record = storage.PullRequestAnalysis(project_id=project, repository_full_name='acme/demo',
                                             number=7, title='Retry me', action='opened',
                                             base_sha='base-sha', head_sha='head-sha',
                                             state='completed', result='{}', comment_url=None)
        db.add(record)
        db.commit()
        analysis_id = record.id
    calls = []
    monkeypatch.setattr('codepulse.github_pr._token', lambda installation_id: 'token')
    monkeypatch.setattr('codepulse.github_pr.github_archive', lambda *args, **kwargs: b'archive')
    monkeypatch.setattr('codepulse.github_pr.unpack', lambda value: {'app.py': 'def run(): return 1'})
    monkeypatch.setattr('codepulse.github_pr.analyze', lambda head, before=None: {'summary': {}})
    monkeypatch.setattr('codepulse.github_pr.explain', lambda value: {'summary': {}})
    monkeypatch.setattr('codepulse.github_pr._comment', lambda *args: calls.append(args) or 'https://github.com/comment/1')

    _run(analysis_id, 'acme/demo', 7, 'Retry me', 'base-sha', 'head-sha', 123)

    assert calls
    with storage.session() as db:
        saved = db.get(storage.PullRequestAnalysis, analysis_id)
        assert saved.state == 'completed' and saved.comment_url == 'https://github.com/comment/1'


def test_expired_pr_analysis_is_terminal_and_does_not_retry(client, monkeypatch):
    from codepulse.github_pr import _run
    import time

    sign_in(client, 'expired-pr@example.com')
    project = client.post('/api/projects', json={'name': 'Expired PR'}).json()['id']
    with storage.session() as db:
        record = storage.PullRequestAnalysis(project_id=project, repository_full_name='acme/demo',
                                             number=9, title='Expired', action='opened',
                                             base_sha='base', head_sha='head', expires=time.time() - 1)
        db.add(record); db.commit(); analysis_id = record.id
    monkeypatch.setattr('codepulse.github_pr.github_archive', lambda *args, **kwargs: pytest.fail('expired analysis must not download'))
    _run(analysis_id, 'acme/demo', 9, 'Expired', 'base', 'head', None)
    with storage.session() as db:
        assert db.get(storage.PullRequestAnalysis, analysis_id).state == 'expired'


def test_pr_queue_admission_defers_work_above_bounded_limit(client, monkeypatch):
    import time
    from codepulse.github_pr import receive, PR_QUEUE_LIMIT

    monkeypatch.setattr('codepulse.integrations.github_identity', lambda url, ref=None, verify=False: {
        'url': 'https://github.com/acme/demo', 'full_name': 'acme/demo', 'ref': ref or 'main',
        'default_branch': 'main', 'repository_id': '1'})
    sign_in(client, 'queue-pr@example.com')
    project = client.post('/api/projects', json={'name': 'Queue PR'}).json()['id']
    client.post(f'/api/projects/{project}/snapshots', json={
        'label': 'main', 'files': {'app.py': 'def run(): return 1'},
        'repository_url': 'https://github.com/acme/demo', 'repository_full_name': 'acme/demo',
        'repository_ref': 'main'})
    with storage.session() as db:
        for index in range(PR_QUEUE_LIMIT):
            db.add(storage.PullRequestAnalysis(project_id=project, repository_full_name='acme/demo',
                                               number=index + 1, title='queued', action='opened',
                                               base_sha='base', head_sha=f'queued-{index}',
                                               state='queued', expires=time.time() + 3600))
        db.commit()
    submitted = []
    monkeypatch.setattr('codepulse.github_pr.pool.submit', lambda *args: submitted.append(args))
    result = receive('queue-delivery', 'pull_request', {
        'action': 'opened', 'number': 99, 'repository': {'full_name': 'acme/demo'},
        'pull_request': {'title': 'new', 'base': {'sha': 'base'}, 'head': {'sha': 'head-99'}}})
    assert result['accepted'] and not submitted
    with storage.session() as db:
        saved = db.get(storage.PullRequestAnalysis, result['analysis_id'])
        assert saved.state == 'queued' and saved.next_retry > time.time()

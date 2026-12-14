import io
import json
import zipfile
from urllib.error import HTTPError

import pytest
from fastapi.testclient import TestClient

from codepulse import api, integrations


def test_large_public_repository_is_rejected_before_archive_download(monkeypatch):
    calls = []
    integrations._github_cache.clear()

    def fake_fetch(url, limit):
        calls.append((url, limit))
        return json.dumps({'default_branch': 'main', 'size': 565501}).encode()

    monkeypatch.setattr(integrations, 'fetch', fake_fetch)
    with pytest.raises(ValueError, match='exceeds Render.*12 MB archive budget'):
        integrations.github_archive('https://github.com/kdurga29/TexVision-AI')
    assert len(calls) == 1
    assert calls[0][1] == 1_000_000


def test_github_error_is_returned_without_generic_message(monkeypatch):
    monkeypatch.setattr(api, 'github_identity', lambda url, ref: {
        'url': url, 'full_name': 'kdurga29/TexVision-AI', 'ref': ref or 'main'})
    monkeypatch.setattr(api, 'github_archive', lambda url, ref: (_ for _ in ()).throw(
        ValueError('GitHub reports this repository is about 552.2 MB and it exceeds Render’s 12 MB archive budget.')))
    with TestClient(api.app) as client:
        response = client.post('/api/github', json={'url': 'https://github.com/kdurga29/TexVision-AI'})
    assert response.status_code == 400
    assert '552.2 MB' in response.json()['detail']
    assert 'Repository import failed.' not in response.json()['detail']


def test_explicit_public_ref_avoids_github_api_metadata(monkeypatch):
    calls = []
    monkeypatch.delenv('CODEPULSE_GITHUB_TOKEN', raising=False)
    monkeypatch.delenv('GITHUB_TOKEN', raising=False)

    def fake_fetch(url, limit):
        calls.append(url)
        return b'zip'

    monkeypatch.setattr(integrations, 'fetch', fake_fetch)
    integrations.github_archive('https://github.com/pallets/flask', 'main')
    assert calls == ['https://codeload.github.com/pallets/flask/zip/main']


def test_backend_token_is_sent_only_to_github_api(monkeypatch):
    requests = []
    monkeypatch.setenv('CODEPULSE_GITHUB_TOKEN', 'token-not-printed')

    class Response:
        headers = {}
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def read(self, limit): return b'{}'

    class Opener:
        def open(self, request, timeout):
            requests.append(request)
            return Response()

    monkeypatch.setattr(integrations.urllib.request, 'build_opener', lambda _: Opener())
    integrations.fetch('https://api.github.com/repos/pallets/flask', 1000)
    integrations.fetch('https://codeload.github.com/pallets/flask/zip/main', 1000)
    assert requests[0].get_header('Authorization') == 'Bearer token-not-printed'
    assert requests[1].get_header('Authorization') is None


def test_github_archive_follows_trusted_302_without_forwarding_token(monkeypatch):
    requests = []
    monkeypatch.setenv('CODEPULSE_GITHUB_TOKEN', 'token-not-printed')

    class Response:
        headers = {}
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def read(self, limit): return b'zip-bytes'

    class Opener:
        def open(self, request, timeout):
            requests.append(request)
            if len(requests) == 1:
                raise HTTPError(request.full_url, 302, 'found', {'Location': 'https://codeload.github.com/pallets/flask/zip/main'}, None)
            return Response()

    monkeypatch.setattr(integrations.urllib.request, 'build_opener', lambda *_: Opener())
    assert integrations.fetch('https://api.github.com/repos/pallets/flask/zipball/main', 1000) == b'zip-bytes'
    assert requests[0].get_header('Authorization') == 'Bearer token-not-printed'
    assert requests[1].get_header('Authorization') is None
    assert requests[1].get_header('Accept') == 'application/zip'
    assert requests[1].get_header('Host') is None


def test_github_archive_rejects_untrusted_redirect(monkeypatch):
    class Opener:
        def open(self, request, timeout):
            raise HTTPError(request.full_url, 302, 'found', {'Location': 'https://evil.example/archive.zip'}, None)

    monkeypatch.setattr(integrations.urllib.request, 'build_opener', lambda *_: Opener())
    with pytest.raises(ValueError, match='redirect destination'):
        integrations.fetch('https://api.github.com/repos/pallets/flask/zipball/main', 1000)


def test_zip_import_still_accepts_small_source_archive():
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as archive:
        archive.writestr('repo/main.py', 'def main():\n    return 1\n')
    with TestClient(api.app) as client:
        response = client.post('/api/import', content=stream.getvalue())
    assert response.status_code == 200
    assert response.json()['symbols'] == ['main.main']

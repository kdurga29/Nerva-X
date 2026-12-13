import json
import os
from urllib.error import HTTPError

import pytest

from codepulse import inference


class Response:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit):
        return json.dumps({'choices': [{'message': {'content': '{"ok": true}'}}],
                           'usage': {'completion_tokens': 3, 'prompt_tokens': 4}}).encode()


def test_groq_generation_is_backend_only_and_structured(monkeypatch):
    seen = {}

    def fake_open(request, timeout):
        seen['url'] = request.full_url
        seen['auth'] = request.get_header('Authorization')
        seen['payload'] = json.loads(request.data)
        return Response()

    monkeypatch.setenv('GROQ_API_KEY', '  "test-secret"  ')
    monkeypatch.delenv('CODEPULSE_OLLAMA_MODEL', raising=False)
    monkeypatch.setattr(inference.urllib.request, 'urlopen', fake_open)
    result = inference.generate('return JSON', schema={'type': 'object'}, max_tokens=20, timeout=5)
    assert result['provider'] == 'groq'
    assert result['model'] == 'openai/gpt-oss-20b'
    assert seen['url'].endswith('/chat/completions')
    assert seen['auth'] == 'Bearer test-secret'
    assert seen['payload']['response_format'] == {'type': 'json_object'}
    assert 'test-secret' not in repr(result)


def test_groq_rate_limit_is_sanitized(monkeypatch):
    def fake_open(request, timeout):
        raise HTTPError(request.full_url, 429, 'limited', {}, None)

    monkeypatch.setenv('GROQ_API_KEY', 'test-secret')
    monkeypatch.setattr(inference.urllib.request, 'urlopen', fake_open)
    with pytest.raises(inference.ModelUnavailable, match='rate limit') as error:
        inference.generate('test', timeout=5)
    assert 'test-secret' not in str(error.value)


def test_groq_forbidden_is_not_misreported_as_authentication(monkeypatch):
    def fake_open(request, timeout):
        raise HTTPError(request.full_url, 403, 'forbidden', {}, None)

    monkeypatch.setenv('GROQ_API_KEY', 'test-secret')
    monkeypatch.setattr(inference.urllib.request, 'urlopen', fake_open)
    with pytest.raises(inference.ModelUnavailable, match='access was denied'):
        inference.generate('test', timeout=5)


def test_ollama_remains_selectable(monkeypatch):
    monkeypatch.delenv('GROQ_API_KEY', raising=False)
    monkeypatch.setenv('CODEPULSE_OLLAMA_MODEL', 'local-coder')
    monkeypatch.setenv('CODEPULSE_AI_PROVIDER', 'ollama')
    assert inference.configured_provider() == 'ollama'

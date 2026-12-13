import types

import pytest

from codepulse import inference


class Completion:
    model = 'openai/gpt-oss-20b'
    choices = [types.SimpleNamespace(message=types.SimpleNamespace(content='{"ok": true}'))]
    usage = types.SimpleNamespace(completion_tokens=3, prompt_tokens=4)


def install_fake_sdk(monkeypatch, create):
    class FakeCompletions:
        def create(self, **payload):
            return create(payload)

    class FakeGroq:
        last_key = None

        def __init__(self, *, api_key, timeout, max_retries):
            FakeGroq.last_key = api_key
            self.chat = types.SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setitem(__import__('sys').modules, 'groq', types.SimpleNamespace(Groq=FakeGroq))
    return FakeGroq


def test_groq_generation_is_backend_only_and_structured(monkeypatch):
    seen = {}

    def create(payload):
        seen.update(payload)
        return Completion()

    fake = install_fake_sdk(monkeypatch, create)
    monkeypatch.setenv('GROQ_API_KEY', '  "test-secret"  ')
    monkeypatch.delenv('CODEPULSE_OLLAMA_MODEL', raising=False)
    result = inference.generate('return JSON', schema={'type': 'object'}, max_tokens=20, timeout=5)
    assert result['provider'] == 'groq'
    assert result['model'] == 'openai/gpt-oss-20b'
    assert fake.last_key == 'test-secret'
    assert seen['response_format'] == {'type': 'json_object'}
    assert 'test-secret' not in repr(result)


class UpstreamError(Exception):
    def __init__(self, status_code, body, request_id='req-test'):
        super().__init__(body)
        self.status_code = status_code
        self.body = {'error': {'message': body}}
        self.request_id = request_id


@pytest.mark.parametrize(('status', 'message'), [(429, 'rate limit'), (403, 'access denied')])
def test_groq_upstream_errors_are_sanitized(monkeypatch, status, message):
    install_fake_sdk(monkeypatch, lambda payload: (_ for _ in ()).throw(UpstreamError(status, 'upstream detail')))
    monkeypatch.setenv('GROQ_API_KEY', 'test-secret')
    with pytest.raises(inference.ModelUnavailable, match=message) as error:
        inference.generate('test', timeout=5)
    assert 'test-secret' not in str(error.value)
    assert 'req-test' in str(error.value)


def test_ollama_remains_selectable(monkeypatch):
    monkeypatch.delenv('GROQ_API_KEY', raising=False)
    monkeypatch.setenv('CODEPULSE_OLLAMA_MODEL', 'local-coder')
    monkeypatch.setenv('CODEPULSE_AI_PROVIDER', 'ollama')
    assert inference.configured_provider() == 'ollama'

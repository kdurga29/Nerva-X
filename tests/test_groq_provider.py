import types

import pytest

from codepulse import inference


class Completion:
    model = 'openai/gpt-oss-120b'
    usage = types.SimpleNamespace(completion_tokens=3, prompt_tokens=4)

    def __init__(self, content='{"ok": true}'):
        self.choices = [types.SimpleNamespace(message=types.SimpleNamespace(content=content))]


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
    result = inference.generate('return JSON', schema={'type': 'object', 'properties': {'ok': {'type': 'boolean', 'title': 'OK'}}}, max_tokens=20, timeout=5)
    assert result['provider'] == 'groq'
    assert result['model'] == 'openai/gpt-oss-120b'
    assert fake.last_key == 'test-secret'
    assert seen['response_format']['type'] == 'json_schema'
    assert seen['response_format']['json_schema']['strict'] is True
    outbound = seen['response_format']['json_schema']['schema']
    assert outbound['required'] == ['ok'] and outbound['additionalProperties'] is False
    assert 'title' not in outbound['properties']['ok']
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


def test_structured_json_validation_gets_one_bounded_retry(monkeypatch):
    calls = []

    def create(payload):
        calls.append(payload)
        if len(calls) == 1:
            raise UpstreamError(400, 'Failed to validate JSON')
        return Completion()

    install_fake_sdk(monkeypatch, create)
    monkeypatch.setenv('GROQ_API_KEY', 'test-secret')
    result = inference.generate('return JSON', schema={'type': 'object'}, timeout=5)
    assert result['provider'] == 'groq'
    assert len(calls) == 2


def test_truncated_structured_response_is_actionable(monkeypatch):
    class Truncated:
        choices = [types.SimpleNamespace(message=types.SimpleNamespace(content='{'), finish_reason='length')]
        usage = types.SimpleNamespace(completion_tokens=4, prompt_tokens=4)

    install_fake_sdk(monkeypatch, lambda payload: Truncated())
    monkeypatch.setenv('GROQ_API_KEY', 'test-secret')
    with pytest.raises(inference.ModelUnavailable, match='truncated'):
        inference.generate('return JSON', schema={'type': 'object'}, timeout=5)


def test_repository_assistant_and_patch_paths_use_structured_sdk(monkeypatch):
    from codepulse.integrations import assistant
    from codepulse.local_model import candidate
    responses = iter([Completion('{"selections":[0],"uncertain":true}'),
                      Completion('{"edits":[{"old":"    return a - b","new":"    return a + b"}],"explanation":"Fixes the arithmetic in core.py:2."}')])
    install_fake_sdk(monkeypatch, lambda payload: next(responses))
    monkeypatch.setenv('GROQ_API_KEY', 'test-secret')
    files = {'core.py': 'def total(a, b):\n    return a - b\n'}
    evidence = [{'file': 'core.py', 'line': 1, 'end': 2, 'text': files['core.py']}]
    answer = assistant(files, 'How does total work?', prepared=(evidence, {}))
    assert answer['citation_check'].startswith('exact snapshot')
    monkeypatch.setattr('codepulse.local_model.retrieve', lambda *args: [])
    patch = candidate(files, 'core.py', 'Fix total arithmetic')
    assert patch['corrected'].endswith('return a + b\n')

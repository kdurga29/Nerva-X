"""Edit validation contracts; no claim of model inference from these tests."""
import pytest
from codepulse.local_model import Edit, apply_edits


def test_exact_unique_model_edits_preserve_the_rest():
    assert apply_edits('def f():\n return 1\n',[Edit(old='return 1',new='return 2')])=='def f():\n return 2\n'
    with pytest.raises(ValueError,match='unique'):
        apply_edits('x=1\ny=1',[Edit(old='1',new='2')])
    with pytest.raises(ValueError):
        apply_edits('return 1',[Edit(old='return 2',new='return 3')])
    with pytest.raises(ValueError):
        apply_edits('return 1',[Edit(old='return 1',new='return 1')])


def test_named_function_repair_rejects_edits_to_an_unrelated_function(monkeypatch):
    import json
    from codepulse import inference
    from codepulse.local_model import candidate
    def generated(*args,**kwargs):
        choices=kwargs['schema']['$defs']['Edit']['properties']['old']['enum']
        assert ' return 9' not in choices
        return {'text':json.dumps({'edits':[{'old':' return 9','new':' return 10'}],'explanation':'Explicit out-of-scope contract stub'})}
    monkeypatch.setattr(inference,'generate',generated)
    with pytest.raises(RuntimeError,match='outside the requested function'):
        candidate({'core.py':'def total(a,b):\n return a-b\ndef unrelated():\n return 9\n'},'core.py','Fix total for correct addition')


def test_function_focused_statement_contract_rejects_whole_signature_replacement(monkeypatch):
    import json
    from codepulse import inference
    from codepulse.local_model import candidate
    source='def indexed(items, start=0):\n    return list(enumerate(items))\n'
    def generated(*args,**kwargs):
        choices=kwargs['schema']['$defs']['Edit']['properties']['old']['enum']
        assert choices==['    return list(enumerate(items))']
        return {'text':json.dumps({'edits':[{'old':source.rstrip(),'new':source.replace('start=0','start=42').rstrip()}],
                                  'explanation':'Contract stub reproducing the historical broad-edit mistake.'})}
    monkeypatch.setattr(inference,'generate',generated)
    with pytest.raises(RuntimeError,match='outside the requested function'):
        candidate({'core.py':source},'core.py','Fix indexed argument forwarding without changing its signature')


def test_candidate_contract_rejects_none_strip_runtime_failure():
    from codepulse.local_model import validate_candidate_contract
    with pytest.raises(ValueError, match=r'strip\(\) on nullable value'):
        validate_candidate_contract('def github_link(value=None):\n    return value\n',
                                    'def github_link(value=None):\n    return value.strip()\n')


def test_candidate_contract_allows_guarded_nullable_strip():
    from codepulse.local_model import validate_candidate_contract
    validate_candidate_contract('def github_link(value=None):\n    return value\n',
                                'def github_link(value=None):\n    if value is not None:\n        return value.strip()\n    return None\n')


def test_real_flask_docs_github_link_tuple_unpacking_is_not_false_positive():
    from codepulse.local_model import validate_candidate_contract
    source = '''def github_link(name, rawtext, text, lineno, inliner, options=None, content=None):
    app = inliner.document.settings.env.app
    release = app.config.release
    base_url = "https://github.com/pallets/flask/tree/"
    if text.endswith(">"):
        words, text = text[:-1].rsplit("<", 1)
        words = words.strip()
    else:
        words = None
    if words is None:
        words = "https://example.invalid/" + text
    return words
'''
    validate_candidate_contract(source, source)


def test_bounded_repair_uses_actual_flask_github_link_flow(monkeypatch):
    import json
    from codepulse import inference
    from codepulse.local_model import candidate
    source = '''def github_link(name, rawtext, text, lineno, inliner, options=None, content=None):
    if text.endswith(">"):
        words, text = text[:-1].rsplit("<", 1)
        words = words.strip()
    else:
        words = None
    if words is None:
        words = "https://example.invalid/" + text
    return words
'''
    calls = []
    old = '        words = "https://example.invalid/" + text'
    def generated(*args, **kwargs):
        calls.append(args[0])
        new = old + ('\n        words = None\n        words = words.strip()' if len(calls) == 1 else '\n        words = words.strip()')
        return {'text': json.dumps({'edits': [{'old': old, 'new': new}], 'explanation': 'Bounded repair.'}), 'provider': 'groq'}
    monkeypatch.setattr(inference, 'generate', generated)
    result = candidate({'docs/conf.py': source}, 'docs/conf.py', 'Fix github_link safely')
    assert len(calls) == 2
    assert 'nullable value words' in calls[1]
    assert result['verified'] is False


def test_runtime_safety_errors_are_actionable():
    from codepulse.inference import safe_ai_error
    message = safe_ai_error(RuntimeError('AI patch failed runtime-safety validation. Candidate calls strip() on nullable value words.'))
    assert 'nullable value words' in message


def test_candidate_retries_validation_with_specific_feedback(monkeypatch):
    import json
    from codepulse import inference
    from codepulse.local_model import candidate
    calls = []
    def generated(prompt, **kwargs):
        calls.append(prompt)
        new = '    return value.strip()' if len(calls) == 1 else '    return (value or "").strip()'
        return {'text': json.dumps({'edits': [{'old': '    return value', 'new': new}], 'explanation': 'Minimal nullable normalization.'}), 'provider': 'groq'}
    monkeypatch.setattr(inference, 'generate', generated)
    result = candidate({'flask_app.py': 'def github_link(value=None):\n    return value\n'}, 'flask_app.py', 'Fix github_link safely')
    assert len(calls) == 2
    assert 'nullable value' in calls[1]
    assert result['verified'] is False


def test_candidate_rejects_after_two_validation_attempts(monkeypatch):
    import json
    from codepulse import inference
    from codepulse.local_model import candidate
    calls = []
    def generated(*args, **kwargs):
        calls.append(True)
        return {'text': json.dumps({'edits': [{'old': '    return value', 'new': '    return value.strip()'}], 'explanation': 'Unsafe.'})}
    monkeypatch.setattr(inference, 'generate', generated)
    with pytest.raises(RuntimeError, match='runtime-safety validation'):
        candidate({'flask_app.py': 'def github_link(value=None):\n    return value\n'}, 'flask_app.py', 'Fix github_link safely')
    assert len(calls) == 2


def test_candidate_preserves_sanitized_groq_error(monkeypatch):
    from codepulse import inference
    from codepulse.local_model import candidate

    def failed(*args, **kwargs):
        raise inference.ModelUnavailable('Groq request failed (HTTP 429, request_id=req-test).')

    monkeypatch.setattr(inference, 'generate', failed)
    with pytest.raises(RuntimeError, match=r'HTTP 429.*request_id=req-test'):
        candidate({'core.py': 'def total(value):\n    return value\n'}, 'core.py', 'Fix total')

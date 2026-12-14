"""Adversarial grounding/repair contracts. Stubs here are not AI quality evidence."""
import json
import pytest
from codepulse.integrations import validate_quotations, assistant
from codepulse.local_model import validate_candidate_contract


def test_citations_require_exact_snapshot_text_and_line():
    files={'a.py':'def f():\n    return 1\n'}
    passage={'file':'a.py','line':2,'quote':'    return 1'}
    assert validate_quotations(files,[passage],[0])==[passage]
    for bad in ({**passage,'line':1},{**passage,'quote':'    return 2'}):
        with pytest.raises(ValueError,match='does not match'):
            validate_quotations(files,[bad],[0])
    for selection in ([True],[-1],[1],['0'],None):
        with pytest.raises(ValueError):
            validate_quotations(files,[passage],selection)


def test_model_prose_cannot_be_presented_as_a_source_fact(monkeypatch):
    from codepulse import inference
    monkeypatch.setenv('CODEPULSE_OLLAMA_MODEL','contract-stub')
    monkeypatch.setattr(inference,'generate',lambda *a,**k:{'text':json.dumps({
        'selections':[0],'uncertain':False,'answer':'The source converts arrays to a list of tuples.'}), 'provider':'contract stub'})
    files={'a.py':'def enumerate_items(xs):\n    return enumerate(xs)\n'}
    evidence=[{'file':'a.py','line':1,'end':2,'symbol':'a.enumerate_items','text':files['a.py']}]
    result=assistant(files,'How does enumerate_items work?',prepared=(evidence,{}))
    assert 'list of tuples' not in result['answer']
    assert result['grounding']['uncertain'] is True and result['citations_in_answer']
    assert 'Affected callers (static analysis):' in result['answer']
    assert 'Relevant tests (static index):' in result['answer']


def test_missing_support_abstains_without_fabricating_a_citation(monkeypatch):
    from codepulse import inference
    monkeypatch.setenv('CODEPULSE_OLLAMA_MODEL','contract-stub')
    monkeypatch.setattr(inference,'generate',lambda *a,**k:{'text':'{"selections":[],"uncertain":true}'})
    files={'a.py':'def f(): return 1'}
    result=assistant(files,'Which deployment is running?',prepared=([{'file':'a.py','line':1,'end':1,'text':files['a.py']}],{}))
    assert 'cannot establish' in result['answer'] and not result['citations_in_answer']


def test_static_context_ranks_transitive_callers_and_connected_tests(monkeypatch):
    from codepulse.integrations import _static_context
    files = {
        'flask/app.py': 'class Flask:\n    def dispatch_request(self):\n        return 1\n    def full_dispatch_request(self):\n        return self.dispatch_request()\n',
        'tests/test_app.py': 'from flask.app import Flask\ndef test_dispatch():\n    return Flask().full_dispatch_request()\n\ndef test_unrelated():\n    return 2\n',
        'docs/tutorial.py': 'def test_dispatch_request():\n    return 3\n',
    }
    passages = [{'file': 'flask/app.py', 'line': 2, 'quote': '    def dispatch_request(self):',
                 'symbol': 'flask.app.Flask.dispatch_request'}]
    callers, tests, _, context = _static_context(files, passages)
    assert callers[0] == 'flask.app.Flask.full_dispatch_request'
    assert tests == ['tests.test_app.test_dispatch']
    assert context['paths']['flask.app.Flask.full_dispatch_request'][-1] == 'flask.app.Flask.dispatch_request'


def test_assistant_preserves_retrieved_symbol_for_graph_context(monkeypatch):
    from codepulse import inference
    monkeypatch.setenv('CODEPULSE_OLLAMA_MODEL', 'contract-stub')
    monkeypatch.setattr(inference, 'generate', lambda *args, **kwargs: {
        'text': '{"selections":[0],"uncertain":true}', 'provider': 'contract stub'})
    files = {
        'flask/app.py': 'class Flask:\n    def dispatch_request(self):\n        return 1\n    def full_dispatch_request(self):\n        return self.dispatch_request()\n',
        'tests/test_app.py': 'from flask.app import Flask\ndef test_dispatch():\n    return Flask().full_dispatch_request()\n',
    }
    evidence = [{'file': 'flask/app.py', 'line': 1, 'end': 4,
                 'symbol': 'flask.app.Flask.dispatch_request', 'text': files['flask/app.py']}]
    result = assistant(files, 'Explain Flask.dispatch_request', prepared=(evidence, {}))
    assert 'flask.app.Flask.full_dispatch_request' in result['answer']
    assert 'tests.test_app.test_dispatch' in result['answer']
    assert result['grounding']['static_context']['targets'] == ['flask.app.Flask.dispatch_request']


def test_semantic_window_is_bounded_and_keeps_the_query_match():
    from codepulse.retrieval import semantic_window
    source='\n'.join('unrelated line '+str(i) for i in range(100))+'\nreturn prepare_request(session)\n'
    result=semantic_window({'file':'requests.py','line':1,'text':source},'prepare_request')
    assert len(result['text'])<=1000 and 'prepare_request' in result['text']


def test_index_cache_invalidates_source_and_cannot_leak_mutations():
    from codepulse_core.engine import index,_cached_index_report
    files={'cache.py':'def f(): return 1\ndef caller(): return f()'}
    _cached_index_report.cache_clear()
    first=index(files)
    first[1]['cache.caller'].clear()
    assert index(files)[1]['cache.caller']=={'cache.f'}
    assert _cached_index_report.cache_info().hits==1
    changed={'cache.py':files['cache.py'].replace('return f()','return 2')}
    assert not index(changed)[1]['cache.caller']
    assert _cached_index_report.cache_info().maxsize==2


def test_recorded_tqdm_return_regression_is_rejected():
    original='def tenumerate(iterable,start=0):\n    return enumerate(tqdm_class(iterable,start))\n'
    incorrect=original.replace('enumerate(tqdm_class(iterable,start))','tqdm_class(iterable,start)')
    with pytest.raises(ValueError,match='return wrapper'):
        validate_candidate_contract(original,incorrect)
    with pytest.raises(ValueError,match='signatures'):
        validate_candidate_contract(original,original.replace('start=0','start=42'))
    validate_candidate_contract(original,original.replace('enumerate(tqdm_class(iterable,start))','enumerate(tqdm_class(iterable),start)'))


def test_bounded_repair_retries_with_actual_failed_run_feedback(monkeypatch):
    from codepulse import repair
    observations=[]
    failed={'verified':False,'same_test_inventory':True,'regressions':[['','test_f']],
            'runs':{'baseline':{'exit_code':0},'changed':{'tests':[{'name':'test_f','state':'failed'}]},
                    'corrected':{'tests':[{'name':'test_f','state':'failed','detail':'observed expected 42'}]}}}
    outcomes=iter([failed,failed,{**failed,'verified':True}])
    monkeypatch.setattr(repair,'verify_candidate',lambda *a,**k:next(outcomes))
    def propose(*args,**kwargs):
        observations.append(kwargs['feedback'])
        return {'corrected':'def f(): return 42','generation':{'provider':'contract stub'},'verified':False}
    monkeypatch.setattr(repair,'candidate',propose)
    files={'a.py':'def f(): return 1'}
    result=repair.bounded_repair(files,files,'a.py',['test_a.py'],'fix f',approved=True)
    assert len(result['attempts'])==2 and result['verified']
    assert 'observed expected 42' in observations[1]
    with pytest.raises(ValueError,match='approval'):
        repair.bounded_repair(files,files,'a.py',['test_a.py'],'fix f')

from codepulse_core.engine import analyze
from codepulse.jobs import explain


def test_existing_tests_are_mapped_and_untested_affected_functions_are_identified():
    before = {
        'pkg/core.py': 'def target(value):\n    return value\n',
        'pkg/api.py': 'from .core import target\ndef covered():\n    return target(1)\ndef untested():\n    return target(2)\n',
        'tests/test_api.py': 'from pkg.api import covered\ndef test_covered():\n    return covered()\n',
    }
    after = {**before, 'pkg/core.py': 'def target(value, required):\n    return value\n'}
    result = explain(analyze(after, before=before))
    existing = next(item for item in result['tests'] if item['id'] == 'tests.test_api.test_covered')
    assert existing['recommendation_type'] == 'existing'
    assert existing['execution_status'] == 'not_executed'
    assert 'pkg.core.target' in existing['mapped_functions']
    assert any(item['id'] == 'pkg.api.untested' and item['execution_status'] == 'not_executed'
               for item in result['untested_affected'])
    assert any(item['recommendation_type'] == 'suggested' and item['status'] == 'confirmed'
               for item in result['suggested_test_scenarios'])


def test_no_snapshot_comparison_does_not_fabricate_suggestions_or_execution():
    result = explain(analyze({'api.py': 'def target(): return 1'}, changed='api.target'))
    assert len(result['suggested_test_scenarios']) == 1
    suggestion = result['suggested_test_scenarios'][0]
    assert suggestion['target'] == 'api.target'
    assert suggestion['status'] == 'potential'
    assert suggestion['execution_status'] == 'not_executed'
    assert [item['id'] for item in result['untested_affected']] == ['api.target']
    assert all(item['execution_status'] == 'not_executed' for item in result['tests'])


def test_empty_test_layout_reports_no_existing_tests():
    result = explain(analyze({'api.py': 'def target(): return 1\ndef caller(): return target()'}, changed='api.target'))
    assert result['tests'] == []
    assert result['test_mapping'] == []

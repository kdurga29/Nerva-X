from codepulse_core.engine import analyze


def test_removed_public_function_and_class_are_critical_findings():
    result = analyze({'api.py': 'def caller(): return removed()'}, before={
        'api.py': 'def removed(): return 1\nclass Client: pass\ndef caller(): return removed()'})
    kinds = {(item['kind'], item['symbol']) for item in result['breaking_changes']}
    assert ('removed_symbol', 'api.removed') in kinds
    assert ('removed_symbol', 'api.Client') in kinds
    assert result['breaking_summary']['critical'] >= 2


def test_signature_required_parameter_and_return_contract_changes():
    result = analyze({'api.py': 'def fetch(value, required):\n    return value\n'}, before={
        'api.py': 'def fetch(value) -> int:\n    return value\n'})
    signature = next(item for item in result['breaking_changes'] if item['kind'] == 'signature_change')
    returned = next(item for item in result['breaking_changes'] if item['kind'] == 'return_type_change')
    assert signature['required_added'] == ['required']
    assert signature['severity'] == 'Critical' and signature['status'] == 'confirmed'
    assert returned['status'] == 'potential' and returned['before'] == 'int'


def test_invalid_head_does_not_confirm_all_previous_functions_removed():
    before = {'face_biometric.py': '''def register_face():
    return 1

def authenticate_face():
    return 2
'''}
    after = {'face_biometric.py': '''def register_face(username)::
    return 1

def authenticate_face():
    return 2
'''}
    result = analyze(after, before=before)
    removed = [item for item in result['breaking_changes'] if item['kind'] == 'removed_symbol']
    assert not removed
    assert any('could not parse face_biometric.py' in warning and 'unconfirmed' in warning
               for warning in result['warnings'])


def test_unchanged_body_rename_is_confirmed():
    result = analyze({'api.py': 'def renamed(value):\n    return value\n'}, before={
        'api.py': 'def original(value):\n    return value\n'})
    finding = next(item for item in result['breaking_changes'] if item['kind'] == 'renamed_symbol')
    assert finding['status'] == 'potential'
    assert finding['replacement'] == 'api.renamed'


def test_broken_internal_import_and_transitive_impact_are_reported():
    result = analyze({'pkg/__init__.py': 'def other(): return 1',
                      'api.py': 'from pkg import removed\ndef caller(): return removed()\ndef top(): return caller()'}, before={
        'pkg/__init__.py': 'def removed(): return 1',
        'api.py': 'from pkg import removed\ndef caller(): return removed()\ndef top(): return caller()'})
    broken = next(item for item in result['breaking_changes'] if item['kind'] == 'broken_import')
    assert broken['status'] == 'confirmed'
    signature = next((item for item in result['breaking_changes']
                      if item['kind'] == 'removed_symbol' and item['symbol'] == 'pkg.removed'), None)
    assert signature is not None
    assert any(item['id'] == 'api.caller' for item in signature['dependency_impact'])
    assert any(item['id'] == 'api.top' and item['distance'] >= 2 for item in signature['dependency_impact'])

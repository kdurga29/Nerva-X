from codepulse.reports import docx_bytes, payload, pdf_bytes


def sample():
    analysis = {
        'scope': 'Static analysis', 'model': 'static distance baseline',
        'summary': {'affected': 1, 'tests': 1},
        'affected': [{'id': 'pkg.checkout', 'file': 'pkg.py', 'line': 2, 'path': ['pkg.checkout']}],
        'tests': [{'id': 'tests.test_checkout', 'reason': 'Resolved caller path'}],
        'warnings': ['Dynamic calls remain unresolved.']}
    return payload(analysis, {'pkg.py': 'def checkout():\n    return 1\n'}, project_name='Demo', snapshot_label='main', job_state='completed')


def test_report_payload_contains_evidence_and_unverified_status():
    report = sample()
    assert report['source_evidence'][0]['quote'] == 'def checkout():\n    return 1'
    assert report['verification_status'].startswith('Not executed')


def test_pdf_and_word_exports_are_real_documents():
    report = sample()
    assert pdf_bytes(report).startswith(b'%PDF-')
    assert docx_bytes(report).startswith(b'PK')

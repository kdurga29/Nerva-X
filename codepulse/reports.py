"""Small, server-generated analysis reports; no source is executed here."""
import html
import io


def payload(analysis, files, *, project_name, snapshot_label, job_state):
    def evidence(node):
        path, line = node.get('file', ''), int(node.get('line') or 1)
        lines = files.get(path, '').splitlines()
        start, end = max(0, line - 2), min(len(lines), line + 1)
        return {'file': path, 'line': line, 'symbol': node.get('id', ''), 'quote': '\n'.join(lines[start:end])}
    def breaking_evidence(item):
        path, line = item.get('file', ''), int(item.get('line') or 1)
        lines = files.get(path, '').splitlines()
        start, end = max(0, line - 2), min(len(lines), line + 1)
        return {'file': path, 'line': line, 'symbol': item.get('symbol', ''),
                'quote': '\n'.join(lines[start:end]), 'kind': item.get('kind'),
                'severity': item.get('severity'), 'status': item.get('status'),
                'confidence': item.get('confidence'), 'reason': item.get('reason')}
    affected, tests = analysis.get('affected', []), analysis.get('tests', [])
    return {'title': 'Nerva X change impact report', 'project': project_name, 'snapshot': snapshot_label,
            'job_state': job_state, 'scope': analysis.get('scope', 'Static analysis'),
            'model': analysis.get('model', 'static distance baseline'), 'summary': analysis.get('summary', {}),
            'affected_functions': affected[:100],
            'dependency_paths': [{'function': n.get('id', ''), 'path': n.get('path', [])} for n in affected[:100]],
            'breaking_changes': analysis.get('breaking_changes', [])[:100],
            'breaking_summary': analysis.get('breaking_summary', {}),
            'test_mapping': analysis.get('test_mapping', [])[:100],
            'suggested_test_scenarios': analysis.get('suggested_test_scenarios', [])[:100],
            'untested_affected': analysis.get('untested_affected', [])[:100],
            'recommended_tests': tests[:100],
            'source_evidence': ([evidence(n) for n in affected[:50] if n.get('file') in files] +
                                [breaking_evidence(n) for n in analysis.get('breaking_changes', [])[:50] if n.get('file') in files]),
            'verification_status': 'Not executed; this report contains static analysis only.',
            'warnings': analysis.get('warnings', [])}


def _lines(data):
    lines = [data['title'], f"Project: {data['project']}", f"Snapshot: {data['snapshot']}",
             f"Analysis state: {data['job_state']}", f"Scope: {data['scope']}", f"Ranker: {data['model']}", '', 'Summary']
    lines.extend(f"- {key}: {value}" for key, value in data['summary'].items())
    lines.extend(['', 'Affected functions'])
    lines.extend(f"- {x.get('id', '')} ({x.get('file', '')}:{x.get('line', '')})" for x in data['affected_functions'])
    lines.extend(['', 'Dependency paths'])
    lines.extend(f"- {x['function']}: {' -> '.join(x['path']) or 'direct selection'}" for x in data['dependency_paths'])
    lines.extend(['', 'Breaking changes'])
    lines.extend(f"- [{x.get('severity', 'Low')}] {x.get('kind', 'finding')}: {x.get('reason', '')} ({x.get('status', 'potential')}, confidence {x.get('confidence', 'low')})" for x in data.get('breaking_changes', []))
    lines.extend(['', 'Suggested regression scenarios'])
    lines.extend(f"- {x.get('scenario', '')} ({x.get('status', 'potential')}, not executed)" for x in data.get('suggested_test_scenarios', []))
    lines.extend(['', 'Existing test mapping'])
    lines.extend(f"- {x.get('test', '')}: {' -> '.join(x.get('mapped_functions', []))} ({x.get('mapping_kind', 'unmapped')} mapping, {x.get('confidence', 'low')} confidence, not executed)" for x in data.get('test_mapping', []))
    lines.extend(['', 'Potentially affected but untested'])
    lines.extend(f"- {x.get('id', '')} ({x.get('file', '')}:{x.get('line', '')}) — {x.get('reason', '')}" for x in data.get('untested_affected', []))
    lines.extend(['', 'Recommended tests'])
    lines.extend(f"- {x.get('id', '')}: {x.get('reason', 'Review recommended test')}" for x in data['recommended_tests'])
    lines.extend(['', 'Source evidence'])
    for x in data['source_evidence']:
        lines.extend([f"- {x['file']}:{x['line']} {x['symbol']}", x['quote']])
    lines.extend(['', 'Verification', f"- {data['verification_status']}"])
    if data['warnings']:
        lines.extend(['Warnings', *[f"- {x}" for x in data['warnings']]])
    return lines


def pdf_bytes(data):
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Preformatted
    output = io.BytesIO()
    document = SimpleDocTemplate(output, pagesize=letter, leftMargin=42, rightMargin=42, topMargin=42, bottomMargin=42)
    styles, headings = getSampleStyleSheet(), {'Summary', 'Affected functions', 'Dependency paths', 'Breaking changes', 'Suggested regression scenarios', 'Existing test mapping', 'Potentially affected but untested', 'Recommended tests', 'Source evidence', 'Verification', 'Warnings'}
    story = [Paragraph(html.escape(data['title']), styles['Title'])]
    for line in _lines(data)[1:]:
        if line in headings: story.append(Paragraph(html.escape(line), styles['Heading2']))
        elif line.startswith('- '): story.append(Paragraph(html.escape(line), styles['BodyText']))
        elif line: story.append(Preformatted(line, styles['Code']))
        story.append(Spacer(1, 4))
    document.build(story)
    return output.getvalue()


def docx_bytes(data):
    from docx import Document
    output = io.BytesIO(); document = Document()
    document.add_heading(data['title'], 0)
    document.add_paragraph(f"Project: {data['project']} | Snapshot: {data['snapshot']} | State: {data['job_state']}")
    document.add_paragraph(f"Scope: {data['scope']} | Ranker: {data['model']}")
    sections = [('Summary', [f'{k}: {v}' for k, v in data['summary'].items()]),
                ('Affected functions', [f"{x.get('id', '')} ({x.get('file', '')}:{x.get('line', '')})" for x in data['affected_functions']]),
                ('Dependency paths', [f"{x['function']}: {' -> '.join(x['path']) or 'direct selection'}" for x in data['dependency_paths']]),
                ('Breaking changes', [f"[{x.get('severity', 'Low')}] {x.get('kind', 'finding')}: {x.get('reason', '')} ({x.get('status', 'potential')}, confidence {x.get('confidence', 'low')})" for x in data.get('breaking_changes', [])]),
                ('Suggested regression scenarios', [f"{x.get('scenario', '')} ({x.get('status', 'potential')}, not executed)" for x in data.get('suggested_test_scenarios', [])]),
                 ('Existing test mapping', [f"{x.get('test', '')}: {' -> '.join(x.get('mapped_functions', []))} ({x.get('mapping_kind', 'unmapped')} mapping, {x.get('confidence', 'low')} confidence, not executed)" for x in data.get('test_mapping', [])]),
                ('Potentially affected but untested', [f"{x.get('id', '')} ({x.get('file', '')}:{x.get('line', '')}) — {x.get('reason', '')}" for x in data.get('untested_affected', [])]),
                ('Recommended tests', [f"{x.get('id', '')}: {x.get('reason', 'Review recommended test')}" for x in data['recommended_tests']])]
    for heading, entries in sections:
        document.add_heading(heading, level=1)
        for entry in entries: document.add_paragraph(entry, style='List Bullet')
    document.add_heading('Source evidence', level=1)
    for x in data['source_evidence']:
        document.add_paragraph(f"{x['file']}:{x['line']} {x['symbol']}"); document.add_paragraph(x['quote'], style='No Spacing')
    document.add_heading('Verification', level=1); document.add_paragraph(data['verification_status'])
    if data['warnings']:
        document.add_heading('Warnings', level=1)
        for warning in data['warnings']: document.add_paragraph(warning, style='List Bullet')
    document.save(output); return output.getvalue()

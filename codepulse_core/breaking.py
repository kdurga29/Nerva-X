"""Deterministic source-level breaking-change detection."""
import ast
from pathlib import Path


def _module(path):
    parts = Path(path).with_suffix('').parts
    return '.'.join(parts[:-1] if parts[-1] == '__init__' else parts) or '__root__'


def _annotation(node):
    return ast.unparse(node) if node is not None else None


def _signature(node):
    args = node.args
    positional = args.posonlyargs + args.args
    required_positional = len(positional) - len(args.defaults)
    parameters = [{'name': item.arg, 'kind': 'positional', 'required': i < required_positional,
                   'annotation': _annotation(item.annotation)} for i, item in enumerate(positional)]
    if args.vararg:
        parameters.append({'name': args.vararg.arg, 'kind': 'vararg', 'required': False,
                           'annotation': _annotation(args.vararg.annotation)})
    parameters.extend({'name': item.arg, 'kind': 'keyword-only', 'required': default is None,
                       'annotation': _annotation(item.annotation)}
                      for item, default in zip(args.kwonlyargs, args.kw_defaults))
    if args.kwarg:
        parameters.append({'name': args.kwarg.arg, 'kind': 'kwarg', 'required': False,
                           'annotation': _annotation(args.kwarg.annotation)})
    return {'parameters': parameters, 'return': _annotation(node.returns)}


class _Inventory(ast.NodeVisitor):
    def __init__(self, path):
        self.path = path
        self.module = _module(path)
        self.scope = []
        self.declarations = {}
        self.imports = []
        self.references = []

    def _id(self, name):
        return '.'.join([self.module] + [item[0] for item in self.scope] + [name])

    def visit_ClassDef(self, node):
        identifier = self._id(node.name)
        self.declarations[identifier] = {
            'id': identifier, 'kind': 'class', 'file': self.path, 'line': node.lineno,
            'end': node.end_lineno, 'signature': {'bases': [_annotation(x) for x in node.bases]},
            'fingerprint': ast.dump(ast.Module(body=node.body, type_ignores=[]), include_attributes=False),
        }
        self.scope.append((node.name, 'class'))
        self.generic_visit(node)
        self.scope.pop()

    def visit_FunctionDef(self, node):
        identifier = self._id(node.name)
        self.declarations[identifier] = {
            'id': identifier, 'kind': 'function', 'file': self.path, 'line': node.lineno,
            'end': node.end_lineno, 'signature': _signature(node),
            'fingerprint': ast.dump(ast.Module(body=node.body, type_ignores=[]), include_attributes=False),
        }
        self.scope.append((node.name, 'function'))
        self.generic_visit(node)
        self.scope.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Import(self, node):
        self.imports.extend({'kind': 'module', 'module': item.name, 'name': None,
                             'line': node.lineno, 'file': self.path} for item in node.names)

    def visit_ImportFrom(self, node):
        self.imports.extend({'kind': 'symbol', 'module': node.module or '', 'name': item.name,
                             'level': node.level, 'line': node.lineno, 'file': self.path}
                            for item in node.names if item.name != '*')

    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Load):
            self.references.append({'name': node.id, 'line': node.lineno, 'file': self.path})
        self.generic_visit(node)

    def visit_Attribute(self, node):
        if isinstance(node.ctx, ast.Load):
            try:
                self.references.append({'name': ast.unparse(node), 'line': node.lineno, 'file': self.path})
            except (AttributeError, ValueError):
                pass
        self.generic_visit(node)


def _inventory(files):
    declarations, imports, references, warnings, failed = {}, [], [], [], set()
    for path, source in sorted(files.items()):
        try:
            tree = ast.parse(source, filename=path)
        except (SyntaxError, ValueError) as error:
            failed.add(path)
            line = getattr(error, 'lineno', '?')
            warnings.append(f'Breaking-change scan could not parse {path} at line {line}: {type(error).__name__}; removals are unconfirmed.')
            continue
        item = _Inventory(path)
        item.visit(tree)
        declarations.update(item.declarations)
        imports.extend(item.imports)
        references.extend(item.references)
    return declarations, imports, references, warnings, failed


def _finding(kind, severity, confidence, status, symbol, file, line, reason, **extra):
    return {'kind': kind, 'severity': severity, 'confidence': confidence, 'status': status,
            'symbol': symbol, 'file': file, 'line': line, 'reason': reason,
            'evidence': [{'file': file, 'line': line, 'symbol': symbol, 'detail': reason}], **extra}


def _resolve_import(item):
    if not item.get('level'):
        return item['module']
    current = _module(item['file']).split('.')
    base = current if item['file'].endswith('__init__.py') else current[:-1]
    base = base[:max(0, len(base) - item['level'] + 1)]
    return '.'.join(base + ([item['module']] if item['module'] else []))


def detect(before, after):
    """Return confirmed source contract changes and clearly marked risks."""
    if before is None:
        return [], {'critical': 0, 'high': 0, 'medium': 0, 'low': 0, 'confirmed': 0, 'potential': 0}, []
    old, old_imports, _, old_warnings, old_failed = _inventory(before)
    new, new_imports, new_references, new_warnings, new_failed = _inventory(after)
    unparseable = old_failed | new_failed
    if unparseable:
        old = {key: value for key, value in old.items() if value['file'] not in unparseable}
        new = {key: value for key, value in new.items() if value['file'] not in unparseable}
        new_imports = [item for item in new_imports if item['file'] not in unparseable]
        new_references = [item for item in new_references if item['file'] not in unparseable]
    findings, renamed = [], set()
    added = [value for key, value in new.items() if key not in old]
    for identifier, previous in sorted(old.items()):
        if identifier in new:
            continue
        candidates = [item for item in added if item['kind'] == previous['kind'] and item['file'] == previous['file']
                      and item['fingerprint'] == previous['fingerprint']]
        if candidates:
            replacement = sorted(candidates, key=lambda item: item['id'])[0]
            renamed.add(replacement['id'])
            findings.append(_finding('renamed_symbol', 'High', 'medium', 'potential', identifier,
                                     previous['file'], previous['line'],
                                     f"{identifier} may have been renamed to {replacement['id']} with unchanged implementation; verify callers.",
                                     replacement=replacement['id'], before=identifier, after=replacement['id']))
        public = not identifier.rsplit('.', 1)[-1].startswith('_')
        findings.append(_finding('removed_symbol', 'Critical' if public else 'High', 'high', 'confirmed',
                                 identifier, previous['file'], previous['line'],
                                 f'{identifier} was removed from the public source contract.',
                                 before=identifier))
    for identifier in sorted(old.keys() & new.keys()):
        previous, current = old[identifier], new[identifier]
        if previous['kind'] == 'class' and previous['signature'] != current['signature']:
            findings.append(_finding('api_contract_change', 'High', 'high', 'confirmed', identifier,
                                     current['file'], current['line'],
                                     'Class inheritance contract changed; downstream subclass and isinstance behavior may differ.',
                                     before=previous['signature'], after=current['signature']))
            continue
        if previous['kind'] != 'function' or previous['signature'] == current['signature']:
            continue
        old_params = {item['name']: item for item in previous['signature']['parameters']}
        new_params = {item['name']: item for item in current['signature']['parameters']}
        required_added = sorted(name for name, item in new_params.items()
                                if item['required'] and name not in old_params)
        required_removed = sorted(name for name, item in old_params.items()
                                  if item['required'] and name not in new_params)
        changed = sorted(name for name in old_params.keys() & new_params.keys()
                         if old_params[name] != new_params[name])
        severity = 'Critical' if required_added else 'High'
        detail = []
        if required_added: detail.append('required parameters added: ' + ', '.join(required_added))
        if required_removed: detail.append('required parameters removed: ' + ', '.join(required_removed))
        if changed: detail.append('parameter contract changed: ' + ', '.join(changed))
        findings.append(_finding('signature_change', severity, 'high', 'confirmed', identifier,
                                 current['file'], current['line'], '; '.join(detail) or 'Function signature changed.',
                                 required_added=required_added, required_removed=required_removed,
                                 changed_parameters=changed, before=previous['signature'], after=current['signature']))
        if previous['signature']['return'] != current['signature']['return']:
            findings.append(_finding('return_type_change', 'Medium', 'medium', 'potential', identifier,
                                     current['file'], current['line'],
                                     'Return annotation changed; runtime compatibility requires review.',
                                     before=previous['signature']['return'], after=current['signature']['return']))
    modules = {_module(path) for path in after}
    symbols = set(new)
    for item in new_imports:
        module_name = _resolve_import(item)
        if module_name not in modules and not any(value.startswith(module_name + '.') for value in symbols):
            continue
        if item['kind'] == 'module':
            if module_name not in modules:
                findings.append(_finding('broken_import', 'Critical', 'high', 'confirmed', module_name,
                                         item['file'], item['line'], f'Internal module {module_name} is not present.'))
        elif f'{module_name}.{item["name"]}' not in symbols and module_name not in symbols:
            findings.append(_finding('broken_import', 'Critical', 'high', 'confirmed',
                                     f'{module_name}.{item["name"]}', item['file'], item['line'],
                                     f'Internal symbol {module_name}.{item["name"]} is not present.'))
    old_removed = [key.rsplit('.', 1)[-1] for key in old if key not in new]
    for reference in new_references:
        if reference['name'] in old_removed:
            findings.append(_finding('broken_reference', 'Medium', 'low', 'potential', reference['name'],
                                     reference['file'], reference['line'],
                                     f"Reference to removed name {reference['name']} may no longer resolve."))
    findings.extend(_finding('renamed_symbol', 'High', 'medium', 'potential', identifier,
                             new[identifier]['file'], new[identifier]['line'],
                             f'{identifier} is a new symbol near a changed API; review callers.')
                    for identifier in sorted(set(new) - set(old) - renamed)
                    if identifier.rsplit('.', 1)[-1] in old_removed)
    warnings = old_warnings + new_warnings
    summary = {key: sum(1 for item in findings if item['severity'].lower() == key) for key in ('critical', 'high', 'medium', 'low')}
    summary.update({key: sum(1 for item in findings if item['status'] == key) for key in ('confirmed', 'potential')})
    return findings, summary, warnings

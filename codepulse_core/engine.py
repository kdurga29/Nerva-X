"""Read-only Python change impact analysis. No target code is imported or executed."""
import ast
import difflib
import os
import subprocess
import networkx as nx
import copy
from functools import lru_cache
from collections import defaultdict, deque
from pathlib import Path

SKIP = {'.git', '.venv', 'venv', 'node_modules', '__pycache__', '.tox', 'build', 'dist'}
MAX_FILES, MAX_BYTES = 2000, 500_000

def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], stderr=subprocess.PIPE, timeout=30)

def module(path):
    parts = Path(path).with_suffix('').parts
    return '.'.join(parts[:-1] if parts[-1] == '__init__' else parts) or '__root__'

def sources(root, rev=None):
    root = Path(root).resolve()
    if not root.is_dir(): raise ValueError('Repository directory does not exist')
    files, warnings = {}, []
    if rev:
        paths = git(root, 'ls-tree', '-r', '-z', '--name-only', rev).decode('utf-8', 'replace').split('\0')
    else:
        paths = []
        for directory, dirs, names in os.walk(root):
            dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith('.') and not (Path(directory)/d).is_symlink())
            paths.extend((Path(directory) / n).relative_to(root).as_posix() for n in sorted(names) if n.endswith('.py'))
    for p in sorted(paths):
        if not p.endswith('.py') or any(x in SKIP for x in Path(p).parts): continue
        if len(files) >= MAX_FILES: warnings.append('File limit reached; analysis incomplete.'); break
        try:
            if rev: raw = git(root, 'show', f'{rev}:{p}')
            else:
                f = root/p
                if f.is_symlink() or f.stat().st_size > MAX_BYTES: warnings.append(f'Skipped {p}'); continue
                raw = f.read_bytes()
            if len(raw) > MAX_BYTES: warnings.append(f'Skipped oversized {p}'); continue
            files[p] = raw.decode('utf-8-sig')
        except (OSError, UnicodeError, subprocess.SubprocessError): warnings.append(f'Unable to read {p}')
    return files, warnings

def dotted(node):
    if isinstance(node, ast.Name): return node.id
    if isinstance(node, ast.Attribute):
        left = dotted(node.value)
        return f'{left}.{node.attr}' if left else None
    return None

class Index(ast.NodeVisitor):
    def __init__(self, path):
        self.path, self.mod = path, module(path)
        self.scope, self.functions, self.calls, self.imports = [], {}, defaultdict(list), {}
        self.scoped_imports = defaultdict(dict)
        self.bindings = defaultdict(set)
    def import_table(self):
        return self.scoped_imports[tuple(self.scope)] if self.scope else self.imports
    def visit_Import(self, node):
        for a in node.names: self.import_table()[a.asname or a.name.split('.')[0]] = a.name if a.asname else a.name.split('.')[0]
    def visit_ImportFrom(self, node):
        base = self.mod.split('.') if self.path.endswith('__init__.py') else self.mod.split('.')[:-1]
        if node.level: base = base[:max(0,len(base)-node.level+1)]
        else: base = []
        prefix = '.'.join(base + ([node.module] if node.module else []))
        for a in node.names:
            if a.name != '*': self.import_table()[a.asname or a.name] = '.'.join(filter(None,[prefix,a.name]))
    def visit_ClassDef(self, node):
        self.scope.append((node.name,'class')); self.generic_visit(node); self.scope.pop()
    def visit_FunctionDef(self, node):
        name = '.'.join([self.mod]+[x[0] for x in self.scope]+[node.name])
        self.scope.append((node.name,'function'))
        args = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
        if node.args.vararg: args += [node.args.vararg]
        if node.args.kwarg: args += [node.args.kwarg]
        self.bindings[tuple(self.scope)].update(a.arg for a in args)
        self.functions[name] = {'id':name,'file':self.path,'line':node.lineno,'end':node.end_lineno,'signature':ast.dump(node.args,include_attributes=False),'body':ast.dump(node,include_attributes=False),'complexity':1+sum(isinstance(n,(ast.If,ast.For,ast.AsyncFor,ast.While,ast.ExceptHandler,ast.BoolOp,ast.Match)) for n in ast.walk(node)), 'test': node.name.startswith('test_') and (Path(self.path).name.startswith('test_') or Path(self.path).name.endswith('_test.py') or 'tests' in Path(self.path).parts)}
        for statement in node.body: self.visit(statement)
        self.scope.pop()
    visit_AsyncFunctionDef = visit_FunctionDef
    def visit_Name(self, node):
        if self.scope and isinstance(node.ctx, ast.Store):
            self.bindings[tuple(self.scope)].add(node.id)
    def visit_Call(self,node):
        if self.scope and self.scope[-1][1]=='function':
            caller='.'.join([self.mod]+[x[0] for x in self.scope]); self.calls[caller].append((dotted(node.func),tuple(self.scope)))
        self.generic_visit(node)

def _build_index_report(files):
    """Return the compatibility index plus auditable call-resolution diagnostics."""
    from .python_resolution import resolve_python
    from .javascript import index_javascript_report
    symbols, graph, warnings, unresolved, report = resolve_python(files)
    js, jgraph, jwarnings, ju, jreport = index_javascript_report(files)
    collisions = symbols.keys() & js.keys()
    if collisions:
        warnings.append('Python/JS symbol collision; JS graph excluded: ' + ', '.join(sorted(collisions)[:10]))
    else:
        symbols.update(js)
        graph.update(jgraph)
        unresolved += ju
        report['unresolved_calls'] += ju
        report['total_calls'] += jreport['total_calls']
        report['resolved_calls'] += jreport['resolved_calls']
        report['unresolved_details'] += jreport['unresolved_details']
        report['resolved_details'] += jreport['resolved_details']
        for category,count in jreport['categories'].items():
            report['categories'][category]=report['categories'].get(category,0)+count
    warnings += jwarnings
    return symbols, graph, warnings, unresolved, report


@lru_cache(maxsize=2)
def _cached_index_report(entries):
    return _build_index_report(dict(entries))


def index_report(files):
    # Snapshot-content keys invalidate on every source change. Return independent
    # structures so downstream analysis cannot mutate another request's graph.
    return copy.deepcopy(_cached_index_report(tuple(sorted(files.items()))))


def index(files):
    return index_report(files)[:4]


def compare(before,after, before_files=None, after_files=None):
    changes={}
    for name in sorted(before.keys()|after.keys()):
        a,b=before.get(name),after.get(name)
        if a and b and a['body']==b['body']: continue
        kind='added' if not a else 'deleted' if not b else 'signature' if a['signature']!=b['signature'] else 'body'
        if before_files is not None and after_files is not None:
            previous = before_files[a['file']].splitlines()[a['line']-1:a['end']] if a else []
            current = after_files[b['file']].splitlines()[b['line']-1:b['end']] if b else []
            churn = sum((j-i)+(l-k) for op,i,j,k,l in difflib.SequenceMatcher(
                a=previous, b=current, autojunk=False).get_opcodes() if op != 'equal')
        else:
            churn = abs((b['end']-b['line']+1 if b else 0)-(a['end']-a['line']+1 if a else 0))+1
        changes[name]={'kind':kind,'churn':max(1,churn)}
    return changes

def analyze(files, changed=None, before=None, ranker=None):
    from .breaking import detect
    symbols,graph,warnings,unresolved,resolution=index_report(files)
    breaking_changes, breaking_summary, breaking_warnings = detect(before, files)
    warnings += breaking_warnings
    if before is not None:
        old,oldgraph,w,u=index(before); warnings+=w; changes=compare(old,symbols,before,files)
        # Retain old edges for deleted functions; conservative union for changed calls.
        for name, info in old.items(): symbols.setdefault(name,info)
        for name,edges in oldgraph.items(): graph.setdefault(name,set()).update(edges)
    else:
        if changed not in symbols: raise ValueError('Unknown function; select a symbol from the repository index.')
        changes={changed:{'kind':'manual','churn':1}}
    reverse=defaultdict(set)
    for caller,edges in graph.items():
        for callee in edges: reverse[callee].add(caller)
    distance={n:0 for n in changes}; paths={n:[n] for n in changes}; q=deque(sorted(changes))
    while q:
        n=q.popleft()
        for caller in sorted(reverse[n]):
            if caller not in distance: distance[caller]=distance[n]+1; paths[caller]=paths[n]+[caller]; q.append(caller)
    tests=[]; affected=[]
    for name, info in sorted(symbols.items()):
        d=distance.get(name); origin=paths[name][0] if d is not None else None
        f=[d if d is not None else 99,len(reverse[name]),info['complexity'],changes[origin]['churn'] if origin else 0,int(changes[origin]['kind'] in {'signature','deleted'} if origin else False)]
        heuristic=(1/(1+d)) if d is not None else 0.0
        item={'id':name,'file':info['file'],'line':info['line'],'test':info['test'],'distance':d,'path':paths.get(name,[]),'features':f,'baseline':heuristic,'score':heuristic}
        if ranker is not None and info["test"]: item['score']=float(ranker.predict_proba([f])[0,1])
        if d is not None: affected.append(item)
        if info['test']: tests.append(item)
    tests.sort(key=lambda x:(-x['score'],x['id'])); affected.sort(key=lambda x:(x['distance'],-x['score'],x['id']))
    edge_evidence = defaultdict(list)
    for evidence in resolution['resolved_details']:
        if evidence.get('target'):
            edge_evidence[(evidence['caller'], evidence['target'])].append(evidence)
    inferred_categories = {'pytest_fixture', 'test_client_route', 'framework_test_client'}
    for item in tests:
        item['recommendation_type'] = 'existing'
        item['execution_status'] = 'not_executed'
        item['risk'] = 'high' if item['distance'] == 0 else 'medium' if item['distance'] is not None else 'unknown'
        item['mapped_functions'] = list(item.get('path', []))
        mapping_evidence = []
        for edge_index in range(len(item['path']) - 1):
            mapping_evidence.extend(edge_evidence.get((item['path'][edge_index + 1], item['path'][edge_index]), []))
        item['mapping_evidence'] = mapping_evidence
        categories = {evidence.get('category') for evidence in mapping_evidence}
        if not mapping_evidence:
            item['mapping_kind'] = 'unmapped'
        elif categories <= inferred_categories:
            item['mapping_kind'] = 'inferred'
        elif categories & inferred_categories:
            item['mapping_kind'] = 'mixed'
        else:
            item['mapping_kind'] = 'resolved'
        if item['distance'] is None:
            item['confidence'] = 'low'
        elif item['mapping_kind'] == 'inferred':
            item['confidence'] = 'medium'
        elif item['distance'] <= 1:
            item['confidence'] = 'high'
        else:
            item['confidence'] = 'medium'
        item['source_evidence'] = [{'file': item['file'], 'line': item['line'], 'symbol': item['id'],
                                    'path': list(item.get('path', [])),
                                    'mapping_kind': item['mapping_kind'],
                                    'mapping_evidence': mapping_evidence}]
    covered = {target for item in tests for target in item.get('mapped_functions', [])}
    untested_affected = [{**item, 'recommendation_type': 'untested', 'execution_status': 'not_executed',
                          'confidence': 'high' if item['distance'] == 0 else 'medium',
                          'risk': 'high' if item['distance'] == 0 else 'medium',
                          'reason': 'Affected function has no existing test with a resolved or inferred static path.'}
                         for item in affected if not item['test'] and item['id'] not in covered]
    suggested = []
    for finding_index, finding in enumerate(breaking_changes):
        kind = finding.get('kind', 'contract_change')
        symbol = finding.get('symbol', 'unknown')
        if kind == 'signature_change':
            scenario = f'Call {symbol} with the previous argument shape and with each required parameter change.'
        elif kind == 'return_type_change':
            scenario = f'Exercise {symbol} and assert the documented return contract for existing callers.'
        elif kind in {'removed_symbol', 'renamed_symbol'}:
            scenario = f'Exercise existing callers of {symbol} and verify import and invocation compatibility.'
        elif kind == 'broken_import':
            scenario = f'Import the affected module and execute its public entry point.'
        else:
            scenario = f'Exercise {symbol} and verify the changed API contract.'
        suggested.append({'id': f"scenario:{kind}:{symbol}:{finding.get('line', finding_index)}",
                          'recommendation_type': 'suggested', 'execution_status': 'not_executed',
                          'severity': finding.get('severity', 'Low'), 'priority': finding.get('severity', 'Low'),
                          'confidence': finding.get('confidence', 'low'), 'status': finding.get('status', 'potential'),
                          'target': symbol, 'scenario': scenario, 'reason': scenario,
                          'file': finding.get('file', ''), 'line': finding.get('line', 0),
                          'source_evidence': finding.get('evidence', []),
                          'dependency_impact': finding.get('dependency_impact', [])})
    suggested_targets = {item.get('target') for item in suggested}
    for item in affected[:8]:
        if item['id'] in covered or item['id'] in suggested_targets:
            continue
        suggested.append({'id': f"scenario:affected:{item['id']}",
                          'recommendation_type': 'suggested', 'execution_status': 'not_executed',
                          'severity': 'High' if item['distance'] == 0 else 'Medium',
                          'priority': 'High' if item['distance'] == 0 else 'Review',
                          'confidence': 'low', 'status': 'potential', 'target': item['id'],
                          'scenario': f"Exercise {item['id']} through its public entry point and assert the current behavior.",
                          'reason': 'No existing test has a resolved or inferred path to this affected function.',
                          'file': item['file'], 'line': item['line'],
                          'source_evidence': [{'file': item['file'], 'line': item['line'], 'symbol': item['id'],
                                               'path': item.get('path', [])}],
                          'dependency_impact': []})
        suggested_targets.add(item['id'])
    dependency_graph = nx.DiGraph(graph)
    cycles = [sorted(c) for c in nx.strongly_connected_components(dependency_graph)
              if len(c) > 1 or (len(c) == 1 and dependency_graph.has_edge(next(iter(c)), next(iter(c))))]
    file_changes = []
    if before is not None:
        file_changes = [{'file': p, 'kind': 'added' if p not in before else 'deleted' if p not in files else 'modified'}
                        for p in sorted(before.keys() | files.keys()) if before.get(p) != files.get(p)]
    categories = resolution['categories']
    internal_unknown = sum(categories.get(key, 0) for key in ('unresolved_local_import', 'super_method', 'class_method', 'constructor', 'constructed_receiver'))
    external, builtins = categories.get('external_dependency', 0), categories.get('builtin', 0)
    coverage = {'resolved_internal':resolution['resolved_calls'], 'external':external, 'builtins':builtins,
                'unresolved_internal':internal_unknown, 'unknown':unresolved-external-builtins-internal_unknown}
    callers = len(set(distance)-changes.keys())
    direct_callees = len({callee for name in changes for callee in graph.get(name, set())})
    for finding in breaking_changes:
        symbol = finding.get('symbol')
        impacted = []
        for name, item_distance in sorted(distance.items(), key=lambda value: (value[1], value[0])):
            if name == symbol or symbol in paths.get(name, []):
                impacted.append({'id': name, 'distance': item_distance, 'path': paths.get(name, [name])})
        finding['dependency_impact'] = impacted[:100]
    for suggestion, finding in zip(suggested, breaking_changes):
        suggestion['dependency_impact'] = finding.get('dependency_impact', [])
    context = {'callers':callers, 'direct_callees':direct_callees,
               'message': ('No function changes were identified. Module-level changes may still affect behavior.' if not changes else
                           'No connected callers were resolved for this selection. This is not proof of independence: dynamic dispatch, fixtures and external entry points can be missed. Impact follows callers; outgoing calls are not automatically affected callers.' if not callers else
                           'Impact follows resolved callers of the changed functions. Unlinked tests are grouped separately and may still fail.')}
    ranking_explanation = ('A learned ranker was explicitly supplied for this analysis.' if ranker is not None else
                          'Imported repositories use static call distance. Trained ML/GNN checkpoints are evaluation artifacts from a small three-project benchmark; none has been validated and promoted for this repository. Scores order tests and are not failure probabilities.')
    return {'call_coverage':coverage,'dependency_context':context,'ranking_explanation':ranking_explanation,
            'resolution_summary':{k:v for k,v in resolution.items() if k not in {'resolved_details','unresolved_details'}},
            'unresolved_details':resolution['unresolved_details'][:200],
            'unresolved_details_truncated':len(resolution['unresolved_details'])>200,
            'changes':changes,'breaking_changes':breaking_changes,'breaking_summary':breaking_summary,
            'test_mapping':[{'test': item['id'], 'mapped_functions': item['mapped_functions'],
                             'confidence': item['confidence'], 'mapping_kind': item['mapping_kind'],
                             'mapping_evidence': item['mapping_evidence'],
                             'execution_status': item['execution_status']}
                            for item in tests],
            'suggested_test_scenarios':suggested,'untested_affected':untested_affected,
            'file_changes':file_changes,'cycles':sorted(cycles),'affected':affected,'tests':tests,
            'symbols':len(symbols),'edges':sum(map(len,graph.values())),'unresolved_calls':unresolved,
            'warnings':warnings,'model':'learned ranking' if ranker is not None else 'static distance baseline',
            'graph_edges':[[a,b] for a in sorted(graph) for b in sorted(graph[a]) if a in distance and b in distance]}

def analyze_repo(root, changed=None, commit=None, ranker=None):
    if commit:
        sha=git(root,'rev-parse','--verify','--end-of-options',commit+'^{commit}').decode().strip()
        try: parent=git(root,'rev-parse','--verify',sha+'^').decode().strip()
        except subprocess.CalledProcessError: parent=None
        after,w=sources(root,sha); before,w2=sources(root,parent) if parent else ({},[])
        result=analyze(after,before=before,ranker=ranker); result['warnings']+=w+w2; result['commit']=sha
    else:
        after,w=sources(root); result=analyze(after,changed=changed,ranker=ranker); result['warnings']+=w
    return result

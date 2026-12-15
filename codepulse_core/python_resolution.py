"""Conservative Python call resolution with source evidence for every missing edge.

Source is AST data only. Unknown receiver types are never matched by method name.
"""
import ast
import builtins
import re
from collections import Counter, defaultdict
from pathlib import PurePosixPath


def dotted(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = dotted(node.value)
        return prefix + '.' + node.attr if prefix else None
    return None


def module_name(path, source_layout=False):
    parts = list(PurePosixPath(path).with_suffix('').parts)
    if source_layout and parts and parts[0] == 'src':
        parts.pop(0)
    if parts and parts[-1] == '__init__':
        parts.pop()
    return '.'.join(parts) or '__root__'


class Collector(ast.NodeVisitor):
    def __init__(self, path, module):
        self.path, self.module = path, module
        self.scope = []
        self.functions, self.classes = {}, {}
        self.imports = defaultdict(lambda: defaultdict(set))
        self.assignments = defaultdict(lambda: defaultdict(list))
        self.parameters = defaultdict(set)
        self.globals = defaultdict(set)
        self.calls = []
        self.expression_bindings = []
        self.context_bindings = defaultdict(lambda: defaultdict(list))

    @property
    def key(self):
        return tuple(self.scope)

    def qualified(self, name):
        return '.'.join([self.module] + [name for name, _ in self.scope] + [name])

    def visit_Import(self, node):
        for alias in node.names:
            self.imports[self.key][alias.asname or alias.name.split('.')[0]].add(
                alias.name if alias.asname else alias.name.split('.')[0])

    def visit_ImportFrom(self, node):
        package = self.module.split('.') if self.path.endswith('__init__.py') else self.module.split('.')[:-1]
        if node.level:
            package = package[:max(0, len(package) - node.level + 1)]
        else:
            package = []
        prefix = '.'.join(package + ([node.module] if node.module else []))
        for alias in node.names:
            if alias.name != '*':
                self.imports[self.key][alias.asname or alias.name].add('.'.join(filter(None, [prefix, alias.name])))

    def visit_ClassDef(self, node):
        owner = self.qualified(node.name)
        self.classes[owner] = {'bases': node.bases, 'scope': self.key, 'collector': self}
        self.scope.append((node.name, 'class'))
        for statement in node.body:
            self.visit(statement)
        self.scope.pop()

    def visit_FunctionDef(self, node):
        name = self.qualified(node.name)
        owner = '.'.join([self.module] + [n for n, _ in self.scope]) if self.scope and self.scope[-1][1] == 'class' else None
        self.scope.append((node.name, 'function'))
        args = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
        args += [a for a in (node.args.vararg, node.args.kwarg) if a]
        self.parameters[self.key].update(arg.arg for arg in args)
        decorators = {dotted(d) for d in node.decorator_list}
        receiver = args[0].arg if owner and args and 'staticmethod' not in decorators else None
        routes = []
        fixture = False
        for decorator in node.decorator_list:
            raw = dotted(decorator.func) if isinstance(decorator, ast.Call) else dotted(decorator)
            if raw and raw.rsplit('.', 1)[-1] == 'fixture':
                fixture = True
            if raw and raw.rsplit('.', 1)[-1] in {'route', 'get', 'post', 'put', 'patch', 'delete', 'options', 'head'} and isinstance(decorator, ast.Call):
                if decorator.args and isinstance(decorator.args[0], ast.Constant) and isinstance(decorator.args[0].value, str):
                    routes.append(decorator.args[0].value)
        self.functions[name] = {
            'id': name, 'file': self.path, 'line': node.lineno, 'end': node.end_lineno,
            'signature': ast.dump(node.args, include_attributes=False),
            'body': ast.dump(node, include_attributes=False),
            'complexity': 1 + sum(isinstance(n, (ast.If, ast.For, ast.AsyncFor, ast.While,
                                                 ast.ExceptHandler, ast.BoolOp, ast.Match)) for n in ast.walk(node)),
            'test': node.name.startswith('test_') and (PurePosixPath(self.path).name.startswith('test_')
                or PurePosixPath(self.path).name.endswith('_test.py') or 'tests' in PurePosixPath(self.path).parts),
            '_owner': owner, '_receiver': receiver, '_scope': self.key,
            '_args': [arg.arg for arg in args], '_routes': routes, '_fixture': fixture,
        }
        for statement in node.body:
            self.visit(statement)
        self.scope.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def record_assignment(self, target, value):
        name = dotted(target)
        if name:
            self.assignments[self.key][name].append(value)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for child in target.elts:
                self.record_assignment(child, None)

    def visit_Assign(self, node):
        for target in node.targets:
            self.record_assignment(target, node.value)
        self.visit(node.value)

    def visit_AnnAssign(self, node):
        self.record_assignment(node.target, node.value)
        if node.value:
            self.visit(node.value)

    def visit_AugAssign(self, node):
        self.record_assignment(node.target, None)
        self.visit(node.value)

    def visit_For(self, node):
        self.record_assignment(node.target, None)
        self.generic_visit(node)

    visit_AsyncFor = visit_For

    def visit_With(self, node):
        for item in node.items:
            if item.optional_vars:
                # A context manager returns __enter__'s value, not necessarily
                # the constructed object. Keep separate evidence for test clients.
                name = dotted(item.optional_vars)
                if name:
                    self.context_bindings[self.key][name].append(item.context_expr)
                self.record_assignment(item.optional_vars, None)
        self.generic_visit(node)

    visit_AsyncWith = visit_With

    def visit_Global(self, node):
        self.globals[self.key].update(node.names)

    def visit_Call(self, node):
        if self.scope and self.scope[-1][1] == 'function':
            caller = '.'.join([self.module] + [n for n, _ in self.scope])
            shadowed = set().union(*self.expression_bindings) if self.expression_bindings else set()
            self.calls.append((caller, node, self.key, shadowed))
        self.generic_visit(node)

    def visit_Lambda(self, node):
        for default in node.args.defaults + [d for d in node.args.kw_defaults if d]:
            self.visit(default)
        args = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
        args += [a for a in (node.args.vararg, node.args.kwarg) if a]
        self.expression_bindings.append({arg.arg for arg in args})
        self.visit(node.body)
        self.expression_bindings.pop()

    def visit_ListComp(self, node):
        bindings = set()
        self.expression_bindings.append(bindings)
        for generator in node.generators:
            self.visit(generator.iter)
            bindings.update(n.id for n in ast.walk(generator.target) if isinstance(n, ast.Name))
            for condition in generator.ifs:
                self.visit(condition)
        for expression in ([node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt]):
            self.visit(expression)
        self.expression_bindings.pop()

    visit_SetComp = visit_ListComp
    visit_DictComp = visit_ListComp
    visit_GeneratorExp = visit_ListComp


class Resolver:
    def __init__(self, files):
        self.collectors, self.symbols, self.classes, self.warnings = [], {}, {}, []
        source_layout = any(p.startswith('src/') for p in files) and 'src/__init__.py' not in files
        for path, source in sorted(files.items()):
            if not path.endswith('.py'):
                continue
            try:
                tree = ast.parse(source, filename=path)
            except SyntaxError:
                self.warnings.append(f'Syntax error: {path}')
                continue
            collector = Collector(path, module_name(path, source_layout))
            collector.visit(tree)
            self.collectors.append(collector)
            self.symbols.update(collector.functions)
            self.classes.update(collector.classes)
        self.modules = {c.module for c in self.collectors}
        self.aliases = defaultdict(set)
        for collector in self.collectors:
            for alias, targets in collector.imports[()].items():
                self.aliases[collector.module + '.' + alias].update(targets)
            for alias, values in collector.assignments[()].items():
                if len(values) == 1 and (target := dotted(values[0])):
                    head, _, rest = target.partition('.')
                    imported = collector.imports[()].get(head, set())
                    if len(imported) == 1:
                        target = next(iter(imported)) + ('.' + rest if rest else '')
                    else:
                        target = collector.module + '.' + target
                    self.aliases[collector.module + '.' + alias].add(target)
        self.mro_cache = {}

    def canonical(self, name):
        seen = set()
        for _ in range(32):
            if name in seen:
                return None
            seen.add(name)
            if name in self.symbols or name in self.classes or name in self.modules:
                return name
            prefix = next((name.rsplit('.', n)[0] for n in range(0, name.count('.') + 1)
                           if name.rsplit('.', n)[0] in self.aliases), None)
            if not prefix:
                return name
            targets = self.aliases[prefix]
            if len(targets) != 1:
                return None
            name = next(iter(targets)) + name[len(prefix):]
        return None

    def scopes(self, scope):
        return [scope[:k] for k in range(len(scope), 0, -1) if scope[k-1][1] == 'function'] + [()]

    def lexical(self, collector, scope, raw, seen=None):
        """Resolve a name with lexical binding/shadowing, without executing assignments."""
        seen = set() if seen is None else seen
        identity = (collector.path, scope, raw)
        if identity in seen:
            return None, 'ambiguous_binding'
        seen.add(identity)
        head, _, tail = raw.partition('.')
        for key in self.scopes(scope):
            if head in collector.globals[key]:
                continue
            imports = collector.imports[key].get(head)
            if imports:
                if len(imports) != 1:
                    return None, 'ambiguous_import'
                resolved = self.canonical(next(iter(imports)) + ('.' + tail if tail else ''))
                return resolved, 'import'
            if head in collector.parameters[key]:
                return None, 'parameter_receiver' if tail else 'parameter_callable'
            assignments = collector.assignments[key].get(head)
            if assignments:
                if len(assignments) == 1 and (alias := dotted(assignments[0])):
                    return self.lexical(collector, key, alias + ('.' + tail if tail else ''), seen)
                return None, 'unknown_receiver' if tail else 'dynamic_binding'
            qualified = '.'.join([collector.module] + [n for n, _ in key] + [raw])
            resolved = self.canonical(qualified)
            if resolved in self.symbols or resolved in self.classes or resolved in self.modules:
                return resolved, 'lexical'
        if head in vars(builtins):
            return None, 'builtin'
        return None, 'unknown_receiver' if tail else 'unbound_name'

    def mro(self, owner, active=None):
        if owner in self.mro_cache:
            return self.mro_cache[owner]
        active = set() if active is None else active
        if owner in active:
            return None
        active = active | {owner}
        info = self.classes[owner]
        bases = []
        for expression in info['bases']:
            raw = dotted(expression)
            if raw == 'object':
                continue
            base, _ = self.lexical(info['collector'], info['scope'], raw or '')
            if base not in self.classes:
                return None
            bases.append(base)
        sequences = [self.mro(base, active) for base in bases]
        if any(sequence is None for sequence in sequences):
            return None
        sequences = [list(s) for s in sequences] + [list(bases)]
        result = [owner]
        while any(sequences):
            sequences = [s for s in sequences if s]
            candidate = next((s[0] for s in sequences if not any(s[0] in other[1:] for other in sequences)), None)
            if candidate is None:
                return None
            result.append(candidate)
            sequences = [s[1:] if s and s[0] == candidate else s for s in sequences]
        self.mro_cache[owner] = result
        return result

    def method(self, owner, name, super_call=False):
        if not super_call and owner + '.' + name in self.symbols:
            return owner + '.' + name
        lineage = self.mro(owner)
        if not lineage:
            return None
        return next((base + '.' + name for base in lineage[1:] if base + '.' + name in self.symbols), None)

    def instance_type(self, collector, scope, expression):
        if isinstance(expression, ast.Call):
            raw = dotted(expression.func)
            if raw:
                target, _ = self.lexical(collector, scope, raw)
                return target if target in self.classes else None
        raw = dotted(expression)
        if not raw:
            return None
        caller = '.'.join([collector.module] + [n for n, _ in scope])
        info = self.symbols.get(caller, {})
        receiver, owner = info.get('_receiver'), info.get('_owner')
        if raw == receiver:
            return owner
        values = None
        if receiver and raw.startswith(receiver + '.'):
            # Infer a receiver attribute only if every recorded assignment agrees.
            found = []
            for function in collector.functions.values():
                if function['_owner'] == owner and function['_receiver']:
                    key = function['_receiver'] + raw[len(receiver):]
                    found += collector.assignments[function['_scope']].get(key, [])
            values = found
        else:
            for key in self.scopes(scope):
                if raw in collector.parameters[key] or raw in collector.imports[key]:
                    return None
                if raw in collector.assignments[key]:
                    values = collector.assignments[key][raw]
                    break
        if not values or any(not isinstance(value, ast.Call) or not dotted(value.func) for value in values):
            return None
        targets = {self.lexical(collector, scope, dotted(value.func))[0] for value in values}
        return next(iter(targets)) if len(targets) == 1 and next(iter(targets)) in self.classes else None

    def resolve_call(self, collector, scope, caller, node, shadowed):
        raw = dotted(node.func)
        if raw and raw.split('.')[0] in shadowed:
            return None, 'expression_binding'
        if isinstance(node.func, ast.Attribute):
            receiver = node.func.value
            info = self.symbols[caller]
            if (isinstance(receiver, ast.Call) and isinstance(receiver.func, ast.Name)
                    and receiver.func.id == 'super' and not receiver.args and info['_owner']
                    and 'super' not in shadowed and self.lexical(collector, scope, 'super')[1] == 'builtin'):
                return self.method(info['_owner'], node.func.attr, True), 'super_method'
            owner = self.instance_type(collector, scope, receiver)
            if owner:
                return self.method(owner, node.func.attr), 'constructed_receiver'
        if not raw:
            return None, 'dynamic_callable'
        target, reason = self.lexical(collector, scope, raw)
        if target in self.symbols:
            return target, reason
        if target in self.classes:
            return self.method(target, '__init__'), 'constructor'
        # Statically named class methods, including aliases and re-exported classes.
        if target and '.' in target:
            owner, _, name = target.rpartition('.')
            if owner in self.classes:
                return self.method(owner, name), 'class_method'
        if target:
            local = any(target == module or target.startswith(module + '.') for module in self.modules)
            return None, 'unresolved_local_import' if local else 'external_dependency'
        return None, reason

    def result(self):
        graph = {name: set() for name in self.symbols}
        issues, resolved, categories = [], [], Counter()
        for collector in self.collectors:
            for caller, node, scope, shadowed in collector.calls:
                target, reason = self.resolve_call(collector, scope, caller, node, shadowed)
                evidence = {'caller': caller, 'file': collector.path, 'line': node.lineno,
                            'column': node.col_offset + 1, 'call': ast.unparse(node.func)[:240], 'category': reason}
                if target:
                    graph[caller].add(target)
                    resolved.append(dict(evidence, target=target))
                else:
                    issues.append(evidence)
                    categories[reason] += 1
        route_targets = defaultdict(set)
        fixtures = defaultdict(set)
        for name, info in self.symbols.items():
            for route in info.get('_routes', []):
                route_targets[re.sub(r'<[^>]+>', '{param}', route.rstrip('/') or '/')].add(name)
            if info.get('_fixture'):
                fixtures[name.rsplit('.', 1)[-1]].add(name)
        methods_by_owner = defaultdict(set)
        for name, info in self.symbols.items():
            if info.get('_owner'):
                methods_by_owner[info['_owner']].add(name.rsplit('.', 1)[-1])
        # A test client enters an application through its callable/WSGI path,
        # not by calling the framework dispatch method directly. Select only an
        # unambiguous application lifecycle owner; ambiguous frameworks remain
        # unresolved instead of receiving a guessed edge.
        lifecycle_owners = [owner for owner, methods in methods_by_owner.items()
                            if 'dispatch_request' in methods and ('__call__' in methods or 'wsgi_app' in methods)
                            and not any(part == 'tests' or part.startswith('test_') for part in owner.split('.'))]
        framework_targets = set()
        if len(lifecycle_owners) == 1:
            owner = lifecycle_owners[0]
            entry = owner + '.__call__' if owner + '.__call__' in self.symbols else owner + '.wsgi_app'
            if entry in self.symbols:
                framework_targets.add(entry)

        def is_client_call(collector, scope, receiver):
            raw = dotted(receiver)
            if raw:
                name = raw.rsplit('.', 1)[-1].lower()
                if name in {'client', 'test_client', 'testclient'} or name.endswith('client'):
                    return True
                for key in self.scopes(scope):
                    values = collector.assignments[key].get(raw, []) + collector.context_bindings[key].get(raw, [])
                    if any(isinstance(value, ast.Call) and dotted(value.func)
                           and dotted(value.func).rsplit('.', 1)[-1] == 'test_client'
                           for value in values):
                        return True
            return isinstance(receiver, ast.Call) and dotted(receiver.func) is not None \
                and dotted(receiver.func).rsplit('.', 1)[-1] == 'test_client'

        synthetic = []
        for name, info in self.symbols.items():
            path_parts = set(PurePosixPath(info['file']).parts)
            test_file = 'tests' in path_parts or PurePosixPath(info['file']).name.startswith('test_') \
                or PurePosixPath(info['file']).name.endswith('_test.py')
            if info.get('test'):
                for argument in info.get('_args', []):
                    targets = fixtures.get(argument, set())
                    target = next(iter(targets)) if len(targets) == 1 else None
                    if target and target != name:
                        graph[name].add(target)
                        synthetic.append({'caller': name, 'file': info['file'], 'line': info['line'],
                                          'column': 1, 'call': argument, 'category': 'pytest_fixture', 'target': target})
            if not test_file:
                continue
            collector = next((item for item in self.collectors if name in item.functions), None)
            if not collector:
                continue
            for caller, node, scope, _ in collector.calls:
                if caller != name or not isinstance(node.func, ast.Attribute) or node.func.attr not in {'get', 'post', 'put', 'patch', 'delete', 'options', 'head', 'open', 'request'}:
                    continue
                if is_client_call(collector, scope, node.func.value):
                    for target in sorted(framework_targets):
                        graph[name].add(target)
                        synthetic.append({'caller': name, 'file': info['file'], 'line': node.lineno,
                                          'column': node.col_offset + 1, 'call': ast.unparse(node.func)[:240],
                                          'category': 'framework_test_client', 'target': target,
                                          'reason': 'Test-client HTTP call enters the unambiguous application lifecycle.'})
                if not node.args or not isinstance(node.args[0], ast.Constant) or not isinstance(node.args[0].value, str):
                    continue
                path = re.sub(r'<[^>]+>', '{param}', node.args[0].value.rstrip('/') or '/')
                for target in sorted(route_targets.get(path, ())):
                    graph[name].add(target)
                    synthetic.append({'caller': name, 'file': info['file'], 'line': node.lineno,
                                      'column': node.col_offset + 1, 'call': ast.unparse(node.func)[:240],
                                      'category': 'test_client_route', 'target': target})
        if synthetic:
            resolved.extend(synthetic)
            categories.update(item['category'] for item in synthetic)
        report = {'total_calls': len(issues) + len(resolved), 'resolved_calls': len(resolved),
                  'unresolved_calls': len(issues), 'categories': dict(sorted(categories.items())),
                  'unresolved_details': issues, 'resolved_details': resolved,
                  'source_roots': ['src'] if any(c.path.startswith('src/') and not c.module.startswith('src.') for c in self.collectors) else [],
                  'limitation': 'Static call edges; unknown receiver types and ambiguous bindings stay unresolved.'}
        symbols = {name: {k: v for k, v in info.items() if not k.startswith('_')} for name, info in self.symbols.items()}
        return symbols, graph, self.warnings, len(issues), report


def resolve_python(files):
    return Resolver(files).result()

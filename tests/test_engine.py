import subprocess
from codepulse_core.engine import analyze, index, analyze_repo
from codepulse_core.demo import dataset, demo_result
from codepulse_core.model import train
from fastapi.testclient import TestClient

def test_demo_paths():
    r=demo_result(); tests={t['id'].split('.')[-1]:t for t in r['tests']}
    assert tests['test_invoice']['distance']==3
    assert tests['test_status']['distance'] is None
    assert tests['test_checkout']['path'][0]=='shop.subtotal'

def test_relative_import_and_self():
    files={'pkg/core.py':'def f(): return 1','pkg/api.py':'from .core import f as g\nclass A:\n def method(self): return g()\n def other(self): return self.method()'}
    _,g,_,_=index(files)
    assert g['pkg.api.A.method']=={'pkg.core.f'}
    assert g['pkg.api.A.other']=={'pkg.api.A.method'}


def test_class_method_self_call_resolves_in_flask_dispatch_chain():
    # This is the relevant shape from pallets/flask's Flask class, including
    # the context argument used by current Flask releases.
    source = '''class Flask:
    def dispatch_request(self, ctx):
        return self.make_response(ctx)

    def make_response(self, value):
        return value

    def full_dispatch_request(self, ctx):
        try:
            rv = self.preprocess_request(ctx)
            if rv is None:
                rv = self.dispatch_request(ctx)
        except Exception as e:
            rv = self.handle_user_exception(ctx, e)
        return self.finalize_request(ctx, rv)
'''
    _, graph, _, _ = index({'src/flask/app.py': source})
    assert 'flask.app.Flask.dispatch_request' in graph['flask.app.Flask.full_dispatch_request']

def test_deleted_function():
    old={'a.py':'def f(): return 1\ndef g(): return f()'}; new={'a.py':'def g(): return f()'}
    r=analyze(new,before=old); assert r['changes']['a.f']['kind']=='deleted'; assert any(x['id']=='a.g' for x in r['affected'])

def test_cycle():
    r=analyze({'a.py':'def f(): return g()\ndef g(): return f()'},changed='a.f'); assert len(r['affected'])==2

def test_churn_counts_replaced_lines_even_when_function_length_is_unchanged():
    before = {'a.py': 'def f():\n a=1\n b=2\n return a+b'}
    after = {'a.py': 'def f():\n a=3\n b=4\n return a-b'}
    result = analyze(after, before=before)
    assert result['changes']['a.f']['churn'] == 6

def test_git_snapshot(tmp_path):
    def git(*args): return subprocess.check_output(['git','-C',str(tmp_path),*args])
    git('init','-q'); git('config','user.email','fixture@example.com'); git('config','user.name','Fixture')
    f=tmp_path/'a.py'; f.write_text('def f(): return 1\ndef g(): return f()'); git('add','.'); git('commit','-qm','base'); f.write_text('def f(): return 2\ndef g(): return f()'); git('commit','-qam','change'); sha=git('rev-parse','HEAD').decode().strip(); f.write_text('def different(): pass')
    r=analyze_repo(tmp_path,commit=sha); assert set(r['changes'])=={'a.f'}; assert r['commit']==sha

def test_analyze_repo_normalizes_windows_paths_for_source_layout(tmp_path):
    source = tmp_path / 'src' / 'flask'
    source.mkdir(parents=True)
    (source / 'app.py').write_text('class Flask:\n def dispatch_request(self): pass\n')
    result = analyze_repo(tmp_path, changed='flask.app.Flask.dispatch_request')
    assert result['changes']['flask.app.Flask.dispatch_request']['kind'] == 'manual'

def test_training():
    rows=dataset(); model,m=train(rows); assert len(rows)==90; assert m['train_changes']+m['held_out_changes']==15; assert 0<=m['average_precision']<=1


def test_package_reexport_and_function_import_scope():
    files = {'pkg/core.py': 'def work(): return 1', 'pkg/__init__.py': 'from .core import work',
             'api.py': 'from pkg import work\ndef call(): return work()',
             'scope.py': 'def first():\n from pkg.core import work\n return work()\ndef second():\n return work()'}
    _, graph, _, _ = index(files)
    assert graph['api.call'] == {'pkg.core.work'}
    assert graph['scope.first'] == {'pkg.core.work'}
    assert graph['scope.second'] == set()


def test_parameter_shadowing_is_unresolved():
    _, graph, _, unresolved = index({'a.py': 'def f(): return 1\ndef caller(f): return f()'})
    assert not graph['a.caller'] and unresolved == 1


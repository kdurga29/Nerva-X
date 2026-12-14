import io,zipfile
from fastapi.testclient import TestClient
from codepulse.api import app,unpack
import pytest
c=TestClient(app)
def archive(files):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:
        for k,v in files.items():z.writestr(k,v)
    return b.getvalue()
def test_home():
    assert 'Nerva X' in c.get('/').text
    assert c.get('/docs').status_code==404
    assert c.get('/app.js').status_code==200
def test_demo():
    r=c.get('/api/demo').json();assert r['summary']['changed']==1;assert r['metrics']['rows']==90;assert all('reason' in t for t in r['tests'])
def test_verify():
    r=c.post('/api/demo/verify').json();assert sum(t['after']=='failed' for t in r['results'])==3;assert all(t['before']==t['fixed']=='passed' for t in r['results'])
def test_import_and_analyze():
    r=c.post('/api/import',content=archive({'repo/a.py':'def f(): return 1\ndef g(): return f()'})).json();assert r['symbols']==['a.f','a.g'];x=c.post('/api/analyze',json={'files':r['files'],'symbol':'a.f'}).json();assert x['summary']['affected']==2
    y=c.post('/api/analyze',json={'files':{'a.py':'def f(): return 2'},'before':{'a.py':'def f(): return 1'}}).json();assert y['changes']['a.f']['kind']=='body'
def test_invalid_archive():
    assert c.post('/api/import',content=b'no').status_code==400
    assert c.post('/api/import',content=archive({'../bad.py':'pass'})).status_code==400
    assert c.post('/api/import',content=archive({'a.py':'x'*500001})).status_code==400

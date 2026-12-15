from codepulse_core.engine import analyze, index


def test_fixture_and_test_client_route_calls_link_to_handler():
    files = {
        'app.py': 'from flask import Flask\napp = Flask(__name__)\n@app.get("/health")\ndef health():\n    return "ok"\n',
        'tests/test_app.py': 'import pytest\n@pytest.fixture\ndef client():\n    return app.test_client()\ndef test_health(client):\n    client.get("/health")\n',
    }
    symbols, graph, _, _ = index(files)
    test_name = 'tests.test_app.test_health'
    assert symbols[test_name]['test'] is True
    assert 'app.health' in graph[test_name]
    assert 'tests.test_app.client' in graph[test_name]


def test_test_client_enters_unambiguous_application_lifecycle_as_inferred_edge():
    files = {
        'app.py': '''class Application:
    def dispatch_request(self, request):
        return self.handler(request)

    def full_dispatch_request(self, request):
        return self.dispatch_request(request)

    def wsgi_app(self, environ, start_response):
        return self.full_dispatch_request(environ)

    def __call__(self, environ, start_response):
        return self.wsgi_app(environ, start_response)
''',
        'tests/test_app.py': '''def test_home(client):
    client.get('/')
''',
    }
    symbols, graph, _, _ = index(files)
    test_name = 'tests.test_app.test_home'
    assert 'app.Application.__call__' in graph[test_name]
    assert symbols['tests.test_app.test_home']['test'] is True


def test_analysis_labels_framework_entry_mapping_as_inferred():
    files = {
        'app.py': '''class Application:
    def dispatch_request(self, request):
        return None

    def wsgi_app(self, environ, start_response):
        return self.dispatch_request(environ)

    def __call__(self, environ, start_response):
        return self.wsgi_app(environ, start_response)
''',
        'tests/test_app.py': 'def test_home(client):\n    client.get("/")\n',
    }
    result = analyze(files, changed='app.Application.dispatch_request')
    mapped = next(item for item in result['tests'] if item['id'] == 'tests.test_app.test_home')
    assert mapped['mapping_kind'] == 'mixed'
    assert mapped['confidence'] == 'medium'
    assert any(edge['category'] == 'framework_test_client' for edge in mapped['mapping_evidence'])
    assert result['test_mapping'][0]['mapping_kind'] == 'mixed'


def test_indirect_test_client_helper_preserves_evidence_path():
    files = {
        'app.py': '''class Application:
    def dispatch_request(self, request):
        return None

    def wsgi_app(self, environ, start_response):
        return self.dispatch_request(environ)

    def __call__(self, environ, start_response):
        return self.wsgi_app(environ, start_response)
''',
        'tests/test_app.py': '''def request_home(client):
    client.get('/')

def test_home(client):
    request_home(client)
''',
    }
    result = analyze(files, changed='app.Application.dispatch_request')
    mapped = next(item for item in result['tests'] if item['id'] == 'tests.test_app.test_home')
    assert mapped['mapping_kind'] == 'mixed'
    assert 'tests.test_app.request_home' in mapped['mapped_functions']
    assert any(edge['category'] == 'framework_test_client' for edge in mapped['mapping_evidence'])

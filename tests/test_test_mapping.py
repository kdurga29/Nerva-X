from codepulse_core.engine import index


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

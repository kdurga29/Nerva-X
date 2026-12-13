from codepulse.retrieval import search


def test_qualified_function_match_precedes_similarly_named_test():
    files = {
        'flask/app.py': 'class Flask:\n    def dispatch_request(self):\n        return 1\n',
        'tests/test_app.py': 'def test_dispatch_request():\n    return 2\n',
    }
    evidence, _ = search(files, 'Explain Flask.dispatch_request behavior', k=2)
    assert evidence[0]['symbol'] == 'flask.app.Flask.dispatch_request'

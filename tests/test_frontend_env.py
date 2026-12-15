import os
import subprocess


SCRIPT = os.path.join(os.path.dirname(__file__), '..', 'scripts', 'verify_frontend_env.mjs')


def run_env(values):
    env = dict(os.environ, NODE_ENV='production', **values)
    return subprocess.run(['node', SCRIPT], env=env, capture_output=True, text=True, timeout=10)


def test_production_frontend_environment_requires_auth_and_https_backend():
    missing = run_env({})
    assert missing.returncode != 0 and 'AUTH_SECRET' in missing.stderr
    valid = run_env({
        'AUTH_SECRET': 'a' * 32, 'AUTH_BACKEND_SECRET': 'b' * 32,
        'AUTH_GOOGLE_ID': 'google-id', 'AUTH_GOOGLE_SECRET': 'c' * 32,
        'AUTH_GITHUB_ID': 'github-id', 'AUTH_GITHUB_SECRET': 'd' * 32,
        'NEXTAUTH_URL': 'https://nerva-x.onrender.com',
        'CODEPULSE_API_URL': 'https://codepulse-api-pw2x.onrender.com',
    })
    assert valid.returncode == 0
    insecure = run_env({
        'AUTH_SECRET': 'a' * 32, 'AUTH_BACKEND_SECRET': 'b' * 32,
        'AUTH_GOOGLE_ID': 'google-id', 'AUTH_GOOGLE_SECRET': 'c' * 32,
        'AUTH_GITHUB_ID': 'github-id', 'AUTH_GITHUB_SECRET': 'd' * 32,
        'NEXTAUTH_URL': 'https://nerva-x.onrender.com',
        'CODEPULSE_API_URL': 'http://internal-api:8000',
    })
    assert insecure.returncode != 0 and 'CODEPULSE_API_URL' in insecure.stderr

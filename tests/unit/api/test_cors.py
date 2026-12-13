import os
import subprocess
import sys


def test_configured_frontend_origin_can_reach_protected_api():
    env = {**os.environ, 'CORS_ALLOWED_ORIGINS': 'https://frontend.example.com'}
    code = '''
from fastapi.testclient import TestClient
from eke_ops.api.app import app
with TestClient(app) as client:
    headers = {'Origin': 'https://frontend.example.com', 'Access-Control-Request-Method': 'GET', 'Access-Control-Request-Headers': 'authorization'}
    preflight = client.options('/api/v1/documents', headers=headers)
    assert preflight.status_code == 200
    assert preflight.headers['access-control-allow-origin'] == headers['Origin']
    response = client.get('/api/v1/documents', headers={'Origin': headers['Origin']})
    assert response.status_code == 401
    assert response.headers['access-control-allow-origin'] == headers['Origin']
    rejected = client.options('/api/v1/documents', headers={**headers, 'Origin': 'https://untrusted.example.com'})
    assert rejected.status_code == 400
'''
    subprocess.run([sys.executable, '-c', code], env=env, check=True)

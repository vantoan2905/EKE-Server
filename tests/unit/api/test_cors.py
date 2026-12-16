from fastapi.testclient import TestClient

from eke_ops.api.app import EkeApplication
from eke_ops.core.config import Settings


def test_configured_frontend_origin_can_reach_protected_api():
    origin = "https://frontend.example.test"
    config = Settings(env={"DATABASE_URL": "sqlite://", "CORS_ALLOWED_ORIGINS": origin})
    headers = {
        "Origin": origin,
        "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "authorization",
    }
    with TestClient(EkeApplication(config)) as client:
        preflight = client.options("/api/v1/documents", headers=headers)
        assert preflight.status_code == 200
        assert preflight.headers["access-control-allow-origin"] == origin
        response = client.get("/api/v1/documents", headers={"Origin": origin})
        assert response.status_code == 401
        assert response.headers["access-control-allow-origin"] == origin
        rejected = client.options(
            "/api/v1/documents", headers={**headers, "Origin": "https://untrusted.example.test"}
        )
        assert rejected.status_code == 400

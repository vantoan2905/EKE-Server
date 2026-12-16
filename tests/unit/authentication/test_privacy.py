from secrets import token_urlsafe

from fastapi.testclient import TestClient

from eke_ops.api.app import EkeApplication
from eke_ops.core.config import Settings
from eke_ops.modules.authentication.dto import Credentials, LoginResponse, ResetPassword


def test_validation_does_not_return_submitted_secrets():
    config = Settings(env={"DATABASE_URL": "sqlite://", "ENABLE_DEMO_AUTH": "true"})
    password = token_urlsafe(140)
    with TestClient(EkeApplication(config)) as client:
        for route in ["/api/v1/auth/login", "/auth/login"]:
            response = client.post(route, json={"email": "user@example.test", "password": password})
            assert response.status_code == 422
            assert password not in response.text
            assert response.json()["detail"][0]["loc"] == ["body", "password"]


def test_passwords_and_tokens_are_hidden_in_representations():
    secret = token_urlsafe()
    assert secret not in repr(Credentials(email="user@example.test", password=secret))
    assert secret not in repr(ResetPassword(token=secret, password=secret))
    response = LoginResponse(
        access_token=secret,
        token_type="bearer",
        expires_in=60,
        user={"id": "id", "display_name": "User", "email": "user@example.test"},
    )
    assert secret not in repr(response)
    assert response.model_dump()["access_token"] == secret


def test_demo_reset_requires_private_delivery():
    config = Settings(
        env={
            "DATABASE_URL": "sqlite://",
            "ENABLE_DEMO_AUTH": "true",
            "ENABLE_DEMO_PASSWORD_RESET": "true",
            "DEMO_RESET_URL": "https://frontend.example.test",
        }
    )
    with TestClient(EkeApplication(config)) as client:
        result = client.post("/api/v1/auth/forgot-password", json={"email": "user@example.test"})
        assert result.status_code == 503

from secrets import token_urlsafe

import pytest

from eke_ops.core import config
from eke_ops.core.config import Settings


def test_file_and_environment_precedence(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("DATABASE_URL=sqlite://\nENABLE_DEMO_AUTH=false\nOCR_LANGUAGE=vie\n")
    monkeypatch.setattr(config, "BACKEND_ENV_FILE", env_file)
    monkeypatch.delenv("DATABASE_URL")
    monkeypatch.delenv("OCR_LANGUAGE", raising=False)
    monkeypatch.setenv("ENABLE_DEMO_AUTH", "true")
    settings = Settings()
    assert settings.enable_demo_auth
    assert settings.ocr_language == "vie"


def test_explicit_mapping_inherits_no_local_secrets(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", token_urlsafe())
    monkeypatch.setenv("OPENAI_API_KEY", token_urlsafe())
    settings = Settings(env={"database_url": "sqlite://"})
    assert settings.jwt_secret_key == ""
    assert settings.openai_api_key == ""
    assert settings.chat_default_mode == "extractive"
    assert not settings.enable_demo_auth
    assert not settings.enable_demo_password_reset
    with pytest.raises(ValueError, match="HOST"):
        settings.listener()


def test_invalid_settings_never_echo_values():
    secret = token_urlsafe()
    with pytest.raises(ValueError, match="DATABASE_URL") as exc:
        Settings(env={"DATABASE_URL": secret})
    assert secret not in str(exc.value)
    with pytest.raises(ValueError, match="ENABLE_DEMO_AUTH") as exc:
        Settings(env={"DATABASE_URL": "sqlite://", "ENABLE_DEMO_AUTH": secret})
    assert secret not in str(exc.value)
    assert secret not in repr(Settings(env={"DATABASE_URL": "sqlite://", "JWT_SECRET_KEY": secret}))


def test_listener_uses_configured_host_and_port():
    env = {"DATABASE_URL": "sqlite://", "API_BIND_ADDRESS": "api.example.test", "API_PORT": "9443"}
    assert Settings(env=env).listener() == (env["API_BIND_ADDRESS"], int(env["API_PORT"]))
    with pytest.raises(ValueError, match="port"):
        Settings(env={**env, "UVICORN_PORT": "65536"}).listener()

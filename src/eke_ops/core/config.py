"""Application settings loaded from environment variables or .env."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    ocr_language: str = "eng"
    ocr_markdown_engine: str = "mock"
    database_url: str
    enable_demo_auth: bool = False
    jwt_secret_key: str = ""
    enable_demo_password_reset: bool = False
    demo_reset_url: str = ""
    cors_allowed_origins: str = ""

    model_config = SettingsConfigDict(env_file=BACKEND_ENV_FILE, extra="ignore")


settings = Settings()

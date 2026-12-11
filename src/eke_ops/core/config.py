"""Application settings loaded from environment variables or .env."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    ocr_language: str = "eng"
    database_url: str
    enable_demo_auth: bool = False
    jwt_secret_key: str = ""
    enable_demo_password_reset: bool = False
    demo_reset_url: str = ""
    cors_allowed_origins: str = ""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()

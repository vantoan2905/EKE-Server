"""Read server configuration from an explicit mapping or the backend environment."""

import json
import os
from collections.abc import Mapping
from pathlib import Path

from dotenv import dotenv_values
from pydantic import TypeAdapter, ValidationError
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

BACKEND_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"
_BOOLEAN = TypeAdapter(bool)


class Settings:
    """An explicit environment is isolated from local files and process secrets."""

    def __init__(self, *, env: Mapping[str, str] | None = None) -> None:
        values = self._environment() if env is None else self._normalize(env)
        self.database_url = self._database_url(values.get("DATABASE_URL", ""))
        self.jwt_secret_key = values.get("JWT_SECRET_KEY", "")
        self.enable_demo_auth = self._flag(values, "ENABLE_DEMO_AUTH")
        self.enable_demo_password_reset = self._flag(values, "ENABLE_DEMO_PASSWORD_RESET")
        self.demo_reset_url = values.get("DEMO_RESET_URL", "")
        self.demo_reset_directory = values.get("DEMO_RESET_DIRECTORY", "")
        self.cors_allowed_origins = values.get("CORS_ALLOWED_ORIGINS", "")
        self.host = values.get("UVICORN_HOST") or values.get("API_BIND_ADDRESS", "")
        self.port = values.get("UVICORN_PORT") or values.get("API_PORT", "")
        self.ocr_language = values.get("OCR_LANGUAGE", "eng")
        self.ocr_markdown_engine = values.get("OCR_MARKDOWN_ENGINE", "mock")
        self.ocr_slm_base_url = values.get("OCR_SLM_BASE_URL", "").strip()
        self.ocr_slm_model = values.get("OCR_SLM_MODEL", "Qwen/Qwen3-1.7B-GGUF:Q8_0").strip()
        self.openai_api_key = values.get("OPENAI_API_KEY", "").strip()
        self.openai_model = values.get("OPENAI_MODEL", "gpt-6.1-terra").strip()
        self.openai_reasoning_effort = values.get("OPENAI_REASONING_EFFORT", "").strip()
        self.chat_default_mode = values.get("CHAT_DEFAULT_MODE", "extractive").strip().lower()
        if self.chat_default_mode not in {"extractive", "slm", "openai"}:
            raise ValueError("CHAT_DEFAULT_MODE must be extractive, slm, or openai")
        self.neo4j_url = values.get("NEO4J_URL", "").strip()
        self.neo4j_user = values.get("NEO4J_USER", "neo4j")
        self.neo4j_password = values.get("NEO4J_PASSWORD", "")
        self.qdrant_url = values.get("QDRANT_URL", "").strip()
        self.qdrant_api_key = values.get("QDRANT_API_KEY", "").strip()
        self.qdrant_collection_prefix = values.get("QDRANT_COLLECTION_PREFIX", "eke_chunks").strip()
        self.embedding_provider = values.get("EMBEDDING_PROVIDER", "fastembed").strip().lower()
        if self.embedding_provider not in {"fastembed", "openai", "hashing"}:
            raise ValueError("EMBEDDING_PROVIDER must be fastembed, openai, or hashing")
        self.embedding_model = values.get("EMBEDDING_MODEL", "").strip()
        self.embedding_cache_dir = values.get("FASTEMBED_CACHE_PATH", "").strip()
        try:
            self.dense_min_score = float(values.get("DENSE_MIN_SCORE", "0") or 0)
        except ValueError:
            raise ValueError("DENSE_MIN_SCORE must be a number") from None
        try:
            prices = json.loads(values.get("MODEL_PRICES_PER_MTOK", "") or "{}")
            if not isinstance(prices, dict):
                raise TypeError
            self.model_prices = {
                str(model): {key: float(value) for key, value in price.items()}
                for model, price in prices.items()
            }
        except (TypeError, ValueError, AttributeError):
            raise ValueError(
                'MODEL_PRICES_PER_MTOK must be JSON like {"model": {"input": 1, "output": 2}}'
            ) from None
        self.search_default_retriever = (
            values.get("SEARCH_DEFAULT_RETRIEVER", "keyword").strip().lower()
        )
        if self.search_default_retriever not in {"keyword", "dense", "hybrid"}:
            raise ValueError("SEARCH_DEFAULT_RETRIEVER must be keyword, dense, or hybrid")
        if self.search_default_retriever != "keyword" and not self.qdrant_url:
            raise ValueError("Set QDRANT_URL to use dense or hybrid retrieval")

    def listener(self) -> tuple[str, int]:
        """Validate the listener only when this process starts its own HTTP server."""
        if not self.host.strip():
            raise ValueError("Set UVICORN_HOST or API_BIND_ADDRESS")
        try:
            port = int(self.port)
        except ValueError:
            raise ValueError("Set UVICORN_PORT or API_PORT to an integer") from None
        if not 1 <= port <= 65535:
            raise ValueError("The HTTP port must be between 1 and 65535")
        return self.host.strip(), port

    @property
    def origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_allowed_origins.split(",") if origin.strip()]

    @classmethod
    def _environment(cls) -> dict[str, str]:
        return {**cls._normalize(dotenv_values(BACKEND_ENV_FILE)), **cls._normalize(os.environ)}

    @staticmethod
    def _normalize(values: Mapping[str, str | None]) -> dict[str, str]:
        return {key.upper(): value for key, value in values.items() if value is not None}

    @staticmethod
    def _database_url(value: str) -> str:
        if not value.strip():
            raise ValueError("DATABASE_URL is required")
        try:
            make_url(value)
        except (ArgumentError, ValueError):
            raise ValueError("Invalid DATABASE_URL") from None
        return value

    @staticmethod
    def _flag(values: Mapping[str, str], name: str) -> bool:
        try:
            return _BOOLEAN.validate_python(values.get(name, "false"))
        except ValidationError:
            raise ValueError(f"{name} must be a boolean") from None


settings = Settings()

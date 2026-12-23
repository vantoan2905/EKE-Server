"""Use isolated defaults for the module-level ASGI app during test collection."""

import os

os.environ.update(
    DATABASE_URL="sqlite://",
    JWT_SECRET_KEY="",
    ENABLE_DEMO_AUTH="false",
    ENABLE_DEMO_PASSWORD_RESET="false",
    DEMO_RESET_URL="",
    DEMO_RESET_DIRECTORY="",
    CORS_ALLOWED_ORIGINS="",
    OCR_MARKDOWN_ENGINE="mock",
    CHAT_DEFAULT_MODE="extractive",
    OPENAI_API_KEY="",
)

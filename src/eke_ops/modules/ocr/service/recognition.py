from functools import lru_cache
from pathlib import Path

from eke_sdk import OCRConfig, get_ocr_modes

from eke_ops.core.config import settings
from eke_ops.modules.ocr.markdown import MarkdownEngine, MarkdownResult, MockMarkdownEngine
from eke_ops.modules.ocr.markdown.sdk_engine import SDKMarkdownEngine


@lru_cache
def get_markdown_engine(name: str | None = None, language: str | None = None) -> MarkdownEngine:
    engine = name if name is not None else settings.ocr_markdown_engine
    if engine == "mock":
        return MockMarkdownEngine()
    mode = next((mode for mode in get_ocr_modes().modes if mode.name == engine), None)
    if mode is None:
        raise ValueError("Unknown OCR_MARKDOWN_ENGINE")
    return SDKMarkdownEngine(
        OCRConfig(
            provider=mode.name,
            device=mode.device,
            language=(language or settings.ocr_language) if engine == "tesseract" else None,
        ),
        mode,
    )


def to_markdown(path: Path, media_type: str) -> MarkdownResult:
    return get_markdown_engine().convert(path, media_type)

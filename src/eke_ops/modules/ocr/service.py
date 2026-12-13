"""OCR use cases: raw text from images with the local SDK, and Markdown for the UI."""
from functools import lru_cache
from pathlib import Path

from eke_sdk import OCR, OCRConfig, result_to_dict
from eke_ops.core.config import settings
from eke_ops.modules.ocr.markdown import MarkdownEngine, MarkdownResult, MockMarkdownEngine


@lru_cache(maxsize=1)
def get_ocr() -> OCR:
    return OCR(OCRConfig(provider="tesseract", language=settings.ocr_language))


def recognize(path: Path) -> dict:
    return result_to_dict(get_ocr().recognize(path))


@lru_cache(maxsize=1)
def get_markdown_engine() -> MarkdownEngine:
    engines = {"mock": MockMarkdownEngine}
    try:
        return engines[settings.ocr_markdown_engine]()
    except KeyError:
        raise ValueError(f"Unknown OCR_MARKDOWN_ENGINE: {settings.ocr_markdown_engine}") from None


def to_markdown(path: Path, media_type: str) -> MarkdownResult:
    return get_markdown_engine().convert(path, media_type)

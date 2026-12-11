"""Run the local OCR SDK against a temporary uploaded image."""
from functools import lru_cache
from pathlib import Path

from eke_sdk import OCR, OCRConfig, result_to_dict
from eke_ops.core.config import settings


@lru_cache(maxsize=1)
def get_ocr() -> OCR:
    return OCR(OCRConfig(provider="tesseract", language=settings.ocr_language))


def recognize(path: Path) -> dict:
    return result_to_dict(get_ocr().recognize(path))

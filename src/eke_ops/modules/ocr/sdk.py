"""Run the local OCR SDK against a temporary uploaded image."""
from functools import lru_cache
from pathlib import Path

from eke_sdk import OCR, OCRConfig, OCRError, ProviderUnavailableError, result_to_dict
from eke_ops.modules.ocr.service import RecognitionFailed, RecognitionUnavailable
from eke_ops.core.config import settings


@lru_cache(maxsize=1)
def get_ocr() -> OCR:
    return OCR(OCRConfig(provider="tesseract", language=settings.ocr_language))


def recognize(path: Path) -> dict:
    try:
        return result_to_dict(get_ocr().recognize(path))
    except ProviderUnavailableError as exc:
        raise RecognitionUnavailable() from exc
    except OCRError as exc:
        raise RecognitionFailed() from exc

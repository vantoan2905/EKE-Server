"""Adapter for the configured OCR SDK."""

from functools import cached_property
from pathlib import Path

from eke_sdk import OCR, OCRConfig, OCRError, ProviderUnavailableError, result_to_dict

from eke_ops.modules.ocr.service import RecognitionFailed, RecognitionUnavailable


class OCRClient:
    def __init__(self, language: str) -> None:
        self.language = language

    @cached_property
    def provider(self) -> OCR:
        return OCR(OCRConfig(provider="tesseract", language=self.language))

    def recognize(self, path: Path) -> dict:
        try:
            return result_to_dict(self.provider.recognize(path))
        except ProviderUnavailableError as exc:
            raise RecognitionUnavailable() from exc
        except OCRError as exc:
            raise RecognitionFailed() from exc

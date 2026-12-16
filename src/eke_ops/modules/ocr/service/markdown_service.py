"""Convert staged PDF and image uploads to Markdown."""

from pathlib import Path
from typing import BinaryIO

from eke_sdk import OCRError, ProviderUnavailableError

from eke_ops.modules.ocr.dto import OCRMarkdownResponse
from eke_ops.modules.ocr.markdown import PDF, MarkdownEngine

from .recognition_failed import RecognitionFailed
from .recognition_unavailable import RecognitionUnavailable
from .upload import MAX_BYTES, Upload

MEDIA_TYPES = {".pdf": PDF, ".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp"}


class MarkdownService:
    def __init__(self, engine: MarkdownEngine, max_bytes: int = MAX_BYTES) -> None:
        self.engine = engine
        self.upload = Upload(max_bytes)

    def convert(self, source: BinaryIO, filename: str | None) -> OCRMarkdownResponse:
        name = Path((filename or "").replace("\\", "/")).name[:255] or "document"
        with self.upload.stage(source, allow_pdf=True) as path:
            media_type = MEDIA_TYPES[path.suffix]
            try:
                result = self.engine.convert(path, media_type)
            except ProviderUnavailableError as exc:
                raise RecognitionUnavailable() from exc
            except OCRError as exc:
                raise RecognitionFailed() from exc
        return OCRMarkdownResponse(
            markdown=result.markdown,
            filename=name,
            media_type=media_type,
            pages=result.pages,
            engine=result.engine,
            is_mock=result.is_mock,
        )

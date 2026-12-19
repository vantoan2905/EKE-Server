"""Convert staged PDF and image uploads to Markdown."""

from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

from eke_sdk import InvalidImageError, OCRError, ProviderUnavailableError
from sqlalchemy.exc import SQLAlchemyError

from eke_ops.modules.ocr.dto import OCRMarkdownResponse
from eke_ops.modules.ocr.markdown import PDF, MarkdownEngine

from .recognition_failed import RecognitionFailed
from .recognition_unavailable import RecognitionUnavailable
from .unsupported_image import UnsupportedImage
from .upload import MAX_BYTES, Upload

MEDIA_TYPES = {".pdf": PDF, ".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp"}


class MarkdownService:
    def __init__(
        self,
        engine: MarkdownEngine,
        max_bytes: int = MAX_BYTES,
        *,
        save_images: Callable[[str, dict[str, object]], dict[str, str]] | None = None,
        save_run: Callable[[str, bytes, OCRMarkdownResponse], str] | None = None,
    ) -> None:
        self.engine = engine
        self.upload = Upload(max_bytes)
        self.save_images = save_images
        self.save_run = save_run

    def convert(
        self,
        source: BinaryIO,
        filename: str | None,
        *,
        account_id: str | None = None,
        persist: bool = False,
    ) -> OCRMarkdownResponse:
        name = Path((filename or "").replace("\\", "/")).name[:255] or "document"
        with self.upload.stage(source, allow_pdf=True) as path:
            media_type = MEDIA_TYPES[path.suffix]
            source_data = path.read_bytes() if persist else None
            try:
                result = self.engine.convert(path, media_type)
            except InvalidImageError as exc:
                raise UnsupportedImage(str(exc)) from exc
            except ProviderUnavailableError as exc:
                raise RecognitionUnavailable() from exc
            except OCRError as exc:
                raise RecognitionFailed() from exc
        image_urls = {}
        if result.images:
            if account_id is None or self.save_images is None:
                raise RecognitionUnavailable()
            try:
                image_urls = self.save_images(account_id, result.images)
            except (OCRError, OSError, SQLAlchemyError) as exc:
                raise RecognitionUnavailable() from exc
        response = OCRMarkdownResponse(
            markdown=result.markdown,
            filename=name,
            media_type=media_type,
            pages=result.pages,
            engine=result.engine,
            is_mock=result.is_mock,
            image_urls=image_urls,
            source_locations=result.source_locations,
        )
        if persist:
            if account_id is None or self.save_run is None or source_data is None:
                raise RecognitionUnavailable()
            try:
                response.ocr_run_id = self.save_run(account_id, source_data, response)
            except SQLAlchemyError as exc:
                raise RecognitionUnavailable() from exc
        return response

"""Use the SDK's shared Markdown result for each real OCR engine."""

from pathlib import Path

from eke_sdk import OCR, InvalidImageError, OCRConfig, OCRMode

from eke_ops.modules.ocr.dto.ocr_markdown_response import OCRSourceLocation

from .markdown_result import MarkdownResult
from .sample import PDF


class SDKMarkdownEngine:
    def __init__(self, config: OCRConfig, mode: OCRMode) -> None:
        self.ocr = OCR(config)
        self.mode = mode

    def convert(self, path: Path, media_type: str) -> MarkdownResult:
        file_type = "pdf" if media_type == PDF else "image"
        if self.mode.file_types and file_type not in self.mode.file_types:
            raise InvalidImageError("This OCR engine does not support the uploaded file type")
        result = self.ocr.recognize(path)
        return MarkdownResult(
            result.md,
            int(result.metadata.get("pages", 1)),
            result.provider,
            False,
            images=result.images,
            source_locations=tuple(
                OCRSourceLocation.model_validate(location, from_attributes=True)
                for location in result.source_locations
            ),
        )

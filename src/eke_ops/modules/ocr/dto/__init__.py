"""OCR response schema shared by the service and HTTP controller."""

from .ocr_markdown_response import OCRMarkdownResponse
from .ocr_region import OCRRegion
from .ocr_response import OCRResponse

__all__ = ["OCRRegion", "OCRResponse", "OCRMarkdownResponse"]

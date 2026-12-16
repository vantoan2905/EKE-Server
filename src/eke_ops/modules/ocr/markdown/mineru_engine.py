"""Adapt the local MinerU provider to the server Markdown contract."""
from pathlib import Path

from eke_sdk import OCR, OCRConfig

from .markdown_result import MarkdownResult


class MinerUMarkdownEngine:
    def __init__(self) -> None:
        self.ocr = OCR(OCRConfig(provider="mineru", device="cuda"))

    def convert(self, path: Path, media_type: str) -> MarkdownResult:
        result = self.ocr.recognize(path)
        return MarkdownResult(result.md, int(result.metadata["pages"]), result.provider, False)

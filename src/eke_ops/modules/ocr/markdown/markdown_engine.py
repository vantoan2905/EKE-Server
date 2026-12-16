from pathlib import Path
from typing import Protocol


from .markdown_result import MarkdownResult


class MarkdownEngine(Protocol):
    def convert(self, path: Path, media_type: str) -> MarkdownResult:
        """Convert one local PDF or image file to Markdown."""
        ...

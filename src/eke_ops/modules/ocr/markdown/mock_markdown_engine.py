from pathlib import Path

from .markdown_result import MarkdownResult
from .sample import (
    MAX_MOCK_PAGES,
    NOTICE,
    PAGE_ONE,
    PDF,
    count_pdf_pages,
    other_page,
)


class MockMarkdownEngine:
    """Generate a sample invoice, counting page markers for PDF files."""

    def __init__(self) -> None:
        self.name = "mock"

    def convert(self, path: Path, media_type: str) -> MarkdownResult:
        pages = count_pdf_pages(path) if media_type == PDF else 1
        shown = min(pages, MAX_MOCK_PAGES)
        parts = [NOTICE, PAGE_ONE]
        parts += [other_page(number) for number in range(2, shown + 1)]
        if pages > shown:
            parts.append(f"<!-- {pages - shown} more page(s) omitted in the mock result -->\n")
        return MarkdownResult("\n".join(parts), pages, self.name, True)

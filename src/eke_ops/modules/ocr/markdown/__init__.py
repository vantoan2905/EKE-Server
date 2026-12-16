"""Engines that turn an uploaded document into Markdown.

Only a mock engine exists for now, so the UI can be built against the final
response shape. A real engine implements ``MarkdownEngine`` and is selected
with the ``OCR_MARKDOWN_ENGINE`` setting; the HTTP contract stays the same."""

from .markdown_engine import MarkdownEngine
from .markdown_result import MarkdownResult
from .mock_markdown_engine import MockMarkdownEngine
from .sample import MAX_MOCK_PAGES, PDF, count_pdf_pages

__all__ = [
    "PDF",
    "MAX_MOCK_PAGES",
    "MarkdownResult",
    "MarkdownEngine",
    "MockMarkdownEngine",
    "count_pdf_pages",
]

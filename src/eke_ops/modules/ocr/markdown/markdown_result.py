from dataclasses import dataclass, field

from eke_ops.modules.ocr.dto.ocr_markdown_response import OCRSourceLocation


@dataclass(frozen=True)
class MarkdownResult:
    markdown: str
    pages: int
    engine: str
    is_mock: bool
    images: dict[str, object] = field(default_factory=dict, repr=False)
    source_locations: tuple[OCRSourceLocation, ...] = ()

from dataclasses import dataclass


@dataclass(frozen=True)
class MarkdownResult:
    markdown: str
    pages: int
    engine: str
    is_mock: bool

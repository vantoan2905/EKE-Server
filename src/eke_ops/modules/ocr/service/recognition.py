from functools import lru_cache
from pathlib import Path

from eke_ops.core.config import settings
from eke_ops.modules.ocr.markdown import MarkdownEngine, MarkdownResult, MockMarkdownEngine


@lru_cache(maxsize=1)
def get_markdown_engine(name: str | None = None) -> MarkdownEngine:
    engine = name if name is not None else settings.ocr_markdown_engine
    if engine != "mock":
        raise ValueError("Unknown OCR_MARKDOWN_ENGINE")
    return MockMarkdownEngine()


def to_markdown(path: Path, media_type: str) -> MarkdownResult:
    return get_markdown_engine().convert(path, media_type)

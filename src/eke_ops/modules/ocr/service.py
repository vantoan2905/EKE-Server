"""Validate and stage an uploaded image for a local recognition provider."""
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import BinaryIO


from eke_ops.core.config import settings
from eke_ops.modules.ocr.markdown import MarkdownEngine, MarkdownResult, MockMarkdownEngine


class UnsupportedImage(Exception):
    pass


class ImageTooLarge(Exception):
    pass


class RecognitionUnavailable(Exception):
    pass


class RecognitionFailed(Exception):
    pass


MAX_BYTES = 25 * 1024 * 1024
CHUNK_BYTES = 1024 * 1024


def image_type(header: bytes) -> str | None:
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if header.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if header.startswith(b"RIFF") and header[8:12] == b"WEBP":
        return ".webp"
    return None


@dataclass(frozen=True)
class ImageRecognitionService:
    recognize_path: Callable[[Path], dict]
    max_bytes: int = MAX_BYTES

    def recognize(self, source: BinaryIO) -> dict:
        header = source.read(12)
        suffix = image_type(header)
        if not suffix:
            raise UnsupportedImage()
        with TemporaryDirectory(prefix="eke-ocr-") as temporary:
            path = Path(temporary) / ("image" + suffix)
            size = 0
            with path.open("wb") as output:
                chunk = header
                while chunk:
                    size += len(chunk)
                    if size > self.max_bytes:
                        raise ImageTooLarge()
                    output.write(chunk)
                    chunk = source.read(CHUNK_BYTES)
            return self.recognize_path(path)


@lru_cache(maxsize=1)
def get_markdown_engine() -> MarkdownEngine:
    engines = {"mock": MockMarkdownEngine}
    try:
        return engines[settings.ocr_markdown_engine]()
    except KeyError:
        raise ValueError(f"Unknown OCR_MARKDOWN_ENGINE: {settings.ocr_markdown_engine}") from None


def to_markdown(path: Path, media_type: str) -> MarkdownResult:
    return get_markdown_engine().convert(path, media_type)

"""Validate and stage uploads in a private temporary directory."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import BinaryIO

from .image_too_large import ImageTooLarge
from .unsupported_image import UnsupportedImage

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


class Upload:
    def __init__(self, max_bytes: int = MAX_BYTES) -> None:
        self.max_bytes = max_bytes

    @contextmanager
    def stage(self, source: BinaryIO, *, allow_pdf: bool = False) -> Iterator[Path]:
        """Identify content without trusting a client-provided name or MIME type."""
        header = source.read(12)
        suffix = ".pdf" if allow_pdf and header.startswith(b"%PDF-") else image_type(header)
        if not suffix:
            raise UnsupportedImage()
        with TemporaryDirectory(prefix="eke-ocr-") as temporary:
            path = Path(temporary) / ("upload" + suffix)
            size = 0
            with path.open("wb") as output:
                chunk = header
                while chunk:
                    size += len(chunk)
                    if size > self.max_bytes:
                        raise ImageTooLarge()
                    output.write(chunk)
                    chunk = source.read(CHUNK_BYTES)
            yield path

"""Validate and stage an uploaded image for a local recognition provider."""
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import BinaryIO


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

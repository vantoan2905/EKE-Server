from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

from .upload import MAX_BYTES, Upload


class ImageRecognitionService:
    def __init__(self, recognize_path: Callable[[Path], dict], max_bytes: int = MAX_BYTES) -> None:
        self.recognize_path = recognize_path
        self.upload = Upload(max_bytes)

    def recognize(self, source: BinaryIO) -> dict:
        with self.upload.stage(source) as path:
            return self.recognize_path(path)

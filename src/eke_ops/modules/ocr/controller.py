"""Authenticated OCR upload endpoint."""
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile
from eke_sdk import OCRError, ProviderUnavailableError
from eke_ops.modules.ocr import service
from eke_ops.modules.ocr.dto import OCRResponse

router = APIRouter(prefix="/ocr", tags=["OCR"])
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


@router.post("/recognize", summary="Recognize text in an image", response_model=OCRResponse)
def recognize(file: Annotated[UploadFile, File(description="PNG, JPEG or WebP image up to 25 MB")]) -> dict:
    """Recognize an uploaded image using the configured local OCR provider.

    Requires a bearer token. The upload is removed after recognition. PDF is
    not yet supported; an unavailable OCR engine returns 503.
    """
    try:
        header = file.file.read(12)
        suffix = image_type(header)
        if not suffix:
            raise HTTPException(status_code=415, detail="unsupported image format")
        file.file.seek(0)
        with TemporaryDirectory(prefix="eke-ocr-") as temporary:
            path = Path(temporary) / ("image" + suffix)
            size = 0
            with path.open("wb") as output:
                while chunk := file.file.read(CHUNK_BYTES):
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise HTTPException(status_code=413, detail="image exceeds 25 MB")
                    output.write(chunk)
            try:
                return service.recognize(path)
            except ProviderUnavailableError as exc:
                raise HTTPException(status_code=503, detail="OCR engine unavailable") from exc
            except OCRError as exc:
                raise HTTPException(status_code=422, detail="image recognition failed") from exc
    finally:
        file.file.close()

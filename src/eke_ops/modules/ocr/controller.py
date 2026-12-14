"""Authenticated OCR upload endpoints."""
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from eke_sdk import OCRError, ProviderUnavailableError
from eke_ops.modules.ocr import service
from eke_ops.modules.ocr.dto import OCRMarkdownResponse, OCRResponse
from eke_ops.modules.ocr.markdown import PDF

from eke_ops.api.dependencies import get_ocr_service
from eke_ops.modules.ocr.service import (ImageRecognitionService, ImageTooLarge, RecognitionFailed,
                                         RecognitionUnavailable, UnsupportedImage)

ServiceDep = Annotated[ImageRecognitionService, Depends(get_ocr_service)]

router = APIRouter(prefix="/ocr", tags=["OCR"])
MAX_BYTES = 25 * 1024 * 1024
CHUNK_BYTES = 1024 * 1024
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp"}


def document_type(header: bytes) -> str | None:
    if header.startswith(b"%PDF-"):
        return ".pdf"
    return service.image_type(header)


@contextmanager
def saved_upload(file: UploadFile, *, allow_pdf: bool) -> Iterator[Path]:
    """Check the upload's real type from its first bytes, store it in a private temporary
    directory with a server-chosen name, and remove it afterwards. The client's file name
    and declared content type are not trusted."""
    try:
        header = file.file.read(12)
        suffix = document_type(header) if allow_pdf else service.image_type(header)
        if not suffix:
            raise HTTPException(status_code=415, detail="unsupported file format" if allow_pdf else "unsupported image format")
        file.file.seek(0)
        with TemporaryDirectory(prefix="eke-ocr-") as temporary:
            path = Path(temporary) / ("upload" + suffix)
            size = 0
            with path.open("wb") as output:
                while chunk := file.file.read(CHUNK_BYTES):
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise HTTPException(status_code=413, detail="file exceeds 25 MB" if allow_pdf else "image exceeds 25 MB")
                    output.write(chunk)
            yield path
    finally:
        file.file.close()


@router.post("/recognize", summary="Recognize text in an image", response_model=OCRResponse)
def recognize(file: Annotated[UploadFile, File(description="PNG, JPEG or WebP image up to 25 MB")],
              service: ServiceDep) -> dict:
    """Recognize an uploaded image using the configured local OCR provider.

    Requires a bearer token. The upload is removed after recognition. PDF is
    not yet supported; an unavailable OCR engine returns 503.
    """
    try:
        return service.recognize(file.file)
    except UnsupportedImage as exc:
        raise HTTPException(status_code=415, detail="unsupported image format") from exc
    except ImageTooLarge as exc:
        raise HTTPException(status_code=413, detail="image exceeds 25 MB") from exc
    except RecognitionUnavailable as exc:
        raise HTTPException(status_code=503, detail="OCR engine unavailable") from exc
    except RecognitionFailed as exc:
        raise HTTPException(status_code=422, detail="image recognition failed") from exc
    finally:
        file.file.close()


@router.post("/markdown", summary="Convert a document to Markdown", response_model=OCRMarkdownResponse)
def markdown(file: Annotated[UploadFile, File(description="PDF, PNG, JPEG or WebP file up to 25 MB")]) -> OCRMarkdownResponse:
    """Return the document's content as Markdown for the OCR workspace to show and edit.

    **Mock:** the default engine returns sample Markdown in the final format and
    sets `is_mock` to true; the file is only checked and, for a PDF, its pages
    counted. Requires a bearer token. The file type is detected from its content;
    other types return 415 and files over 25 MB return 413. The upload is removed
    after processing.
    """
    filename = Path(file.filename or "document").name[:255] or "document"
    with saved_upload(file, allow_pdf=True) as path:
        media_type = PDF if path.suffix == ".pdf" else IMAGE_TYPES[path.suffix]
        try:
            result = service.to_markdown(path, media_type)
        except ProviderUnavailableError as exc:
            raise HTTPException(status_code=503, detail="OCR engine unavailable") from exc
        except OCRError as exc:
            raise HTTPException(status_code=422, detail="document recognition failed") from exc
    return OCRMarkdownResponse(markdown=result.markdown, filename=filename, media_type=media_type,
                               pages=result.pages, engine=result.engine, is_mock=result.is_mock)

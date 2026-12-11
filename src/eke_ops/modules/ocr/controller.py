"""Authenticated OCR upload endpoint."""
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from eke_ops.api.dependencies import get_ocr_service
from eke_ops.modules.ocr.service import (ImageRecognitionService, ImageTooLarge, RecognitionFailed,
                                         RecognitionUnavailable, UnsupportedImage)
from eke_ops.modules.ocr.dto import OCRResponse

ServiceDep = Annotated[ImageRecognitionService, Depends(get_ocr_service)]

router = APIRouter(prefix="/ocr", tags=["OCR"])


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

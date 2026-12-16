"""Authenticated OCR upload endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from eke_ops.api.dependencies import get_markdown_service, get_ocr_service
from eke_ops.modules.ocr.dto import OCRMarkdownResponse, OCRResponse
from eke_ops.modules.ocr.service import (
    ImageRecognitionService,
    ImageTooLarge,
    MarkdownService,
    RecognitionFailed,
    RecognitionUnavailable,
    UnsupportedImage,
)

ServiceDep = Annotated[ImageRecognitionService, Depends(get_ocr_service)]


class OCRController(APIRouter):
    def __init__(self) -> None:
        super().__init__(prefix="/ocr", tags=["OCR"])
        self.add_api_route(
            "/recognize",
            self.recognize,
            methods=["POST"],
            summary="Recognize text in an image",
            response_model=OCRResponse,
        )
        self.add_api_route(
            "/markdown",
            self.markdown,
            methods=["POST"],
            summary="Convert a document to Markdown",
            response_model=OCRMarkdownResponse,
        )

    def recognize(
        self,
        file: Annotated[UploadFile, File(description="PNG, JPEG or WebP image up to 25 MB")],
        service: ServiceDep,
    ) -> dict:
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

    def markdown(
        self,
        file: Annotated[UploadFile, File(description="PDF, PNG, JPEG or WebP file up to 25 MB")],
        service: Annotated[MarkdownService, Depends(get_markdown_service)],
    ) -> OCRMarkdownResponse:
        """Return the document's content as Markdown for the OCR workspace to show and edit.

        **Mock:** the default engine returns sample Markdown in the final format and
        sets `is_mock` to true; the file is only checked and, for a PDF, its pages
        counted. Requires a bearer token. The file type is detected from its content;
        other types return 415 and files over 25 MB return 413. The upload is removed
        after processing.
        """
        try:
            return service.convert(file.file, file.filename)
        except UnsupportedImage as exc:
            raise HTTPException(status_code=415, detail="unsupported file format") from exc
        except ImageTooLarge as exc:
            raise HTTPException(status_code=413, detail="file exceeds 25 MB") from exc
        except RecognitionUnavailable as exc:
            raise HTTPException(status_code=503, detail="OCR engine unavailable") from exc
        except RecognitionFailed as exc:
            raise HTTPException(status_code=422, detail="document recognition failed") from exc
        finally:
            file.file.close()


router = OCRController()

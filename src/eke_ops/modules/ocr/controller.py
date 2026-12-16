"""Authenticated OCR upload endpoints."""

from typing import Annotated
from uuid import UUID

from eke_sdk import get_ocr_modes
from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from sqlalchemy.exc import SQLAlchemyError

from eke_ops.api.dependencies import get_markdown_service, get_ocr_service, get_services
from eke_ops.modules.ocr.dto import OCRMarkdownResponse, OCRResponse
from eke_ops.modules.ocr.dto.ocr_modes_response import OCRModesResponse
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
            "/modes",
            self.modes,
            methods=["GET"],
            response_model=OCRModesResponse,
            summary="List registered OCR modes",
        )
        self.add_api_route(
            "/images/{image_id}",
            self.image,
            methods=["GET"],
            summary="Read an owned OCR image",
        )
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

    def modes(self) -> OCRModesResponse:
        catalog = get_ocr_modes()
        return OCRModesResponse(count=catalog.count, modes=catalog.modes)

    def image(self, image_id: UUID, request: Request) -> Response:
        """Return image bytes only to the account that owns this OCR output."""
        try:
            image = get_services(request).ocr_images.get(image_id, request.state.account.id)
        except SQLAlchemyError as exc:
            raise HTTPException(status_code=503, detail="OCR image store unavailable") from exc
        if image is None:
            raise HTTPException(status_code=404, detail="OCR image not found")
        return Response(
            image.data,
            media_type=image.media_type,
            headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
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
        request: Request,
        file: Annotated[UploadFile, File(description="PDF, PNG, JPEG or WebP file up to 25 MB")],
        service: Annotated[MarkdownService, Depends(get_markdown_service)],
    ) -> OCRMarkdownResponse:
        """Return the document's content as Markdown for the OCR workspace to show and edit.

        The optional engine query parameter selects the model for this request.
        Without it, the server uses OCR_MARKDOWN_ENGINE. The mock engine returns
        sample Markdown with `is_mock` set to true. Requires a bearer token.
        The file type is detected from its content;
        other types return 415 and files over 25 MB return 413. The upload is removed
        after processing.
        """
        try:
            account = getattr(request.state, "account", None)
            return service.convert(
                file.file, file.filename, account_id=account.id if account else None
            )
        except UnsupportedImage as exc:
            raise HTTPException(
                status_code=415, detail=str(exc) or "unsupported file format"
            ) from exc
        except ImageTooLarge as exc:
            raise HTTPException(status_code=413, detail="file exceeds 25 MB") from exc
        except RecognitionUnavailable as exc:
            raise HTTPException(status_code=503, detail="OCR engine unavailable") from exc
        except RecognitionFailed as exc:
            raise HTTPException(status_code=422, detail="document recognition failed") from exc
        finally:
            file.file.close()


router = OCRController()

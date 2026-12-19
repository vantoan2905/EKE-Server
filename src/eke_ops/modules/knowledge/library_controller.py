from typing import Annotated

from eke_sdk import get_ocr_modes
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile

from eke_ops.api.dependencies import get_library_service
from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.knowledge.dto.document_create import DocumentCreate
from eke_ops.modules.knowledge.dto.document_metadata import DocumentMetadata
from eke_ops.modules.knowledge.dto.library_document import LibraryDocument
from eke_ops.modules.knowledge.dto.library_page import LibraryPage
from eke_ops.modules.knowledge.dto.library_query import LibraryQuery
from eke_ops.modules.knowledge.dto.processing_job import ProcessingJob
from eke_ops.modules.knowledge.http_errors import document_http_errors
from eke_ops.modules.knowledge.service.library_service import LibraryService
from eke_ops.modules.users.controller import get_demo_principal

PrincipalDep = Annotated[Principal, Depends(get_demo_principal)]
LibraryDep = Annotated[LibraryService, Depends(get_library_service)]


def validate_engine(engine: str | None) -> None:
    if engine is not None and engine not in {mode.name for mode in get_ocr_modes().modes} | {
        "mock"
    }:
        raise HTTPException(422, "Unknown OCR engine")


class LibraryController(APIRouter):
    def __init__(self) -> None:
        super().__init__(prefix="/documents", tags=["Document library"])
        self.add_api_route("/search", self.search, methods=["POST"], response_model=LibraryPage)
        self.add_api_route(
            "", self.create, methods=["POST"], response_model=ProcessingJob, status_code=202
        )
        self.add_api_route(
            "/{document_id}/library", self.get, methods=["GET"], response_model=LibraryDocument
        )
        self.add_api_route(
            "/{document_id}", self.update, methods=["PATCH"], response_model=LibraryDocument
        )
        self.add_api_route(
            "/{document_id}/archive", self.archive, methods=["POST"], status_code=204
        )

    def search(
        self, body: LibraryQuery, principal: PrincipalDep, service: LibraryDep
    ) -> LibraryPage:
        with document_http_errors():
            return service.search(principal, body)

    def create(
        self,
        request: Request,
        metadata: Annotated[str, Form()],
        principal: PrincipalDep,
        service: LibraryDep,
        file: Annotated[UploadFile | None, File()] = None,
    ) -> ProcessingJob:
        try:
            with document_http_errors():
                body = DocumentCreate.model_validate_json(metadata)
                validate_engine(body.engine)
                return service.create(
                    principal,
                    body,
                    file.file if file else None,
                    file.filename if file else None,
                    request.state.account.id,
                )
        finally:
            if file:
                file.file.close()

    def get(
        self, document_id: str, principal: PrincipalDep, service: LibraryDep
    ) -> LibraryDocument:
        with document_http_errors():
            return service.get(principal, document_id)

    def update(
        self, document_id: str, body: DocumentMetadata, principal: PrincipalDep, service: LibraryDep
    ) -> LibraryDocument:
        with document_http_errors():
            return service.update(principal, document_id, body)

    def archive(self, document_id: str, principal: PrincipalDep, service: LibraryDep) -> None:
        with document_http_errors():
            service.archive(principal, document_id)


router = LibraryController()

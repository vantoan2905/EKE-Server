"""HTTP controller for document access."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from eke_ops.api.dependencies import get_document_service
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal
from eke_ops.modules.knowledge.dto import DocumentResponse, DocumentSummary
from eke_ops.modules.knowledge.service import DocumentNotFound, DocumentService
from eke_ops.modules.users.controller import get_demo_principal

ServiceDep = Annotated[DocumentService, Depends(get_document_service)]


PrincipalDep = Annotated[Principal, Depends(get_demo_principal)]


class DocumentController(APIRouter):
    def __init__(self) -> None:
        super().__init__(tags=["Documents"])
        self.add_api_route(
            "/documents",
            self.list_documents,
            methods=["GET"],
            summary="List documents accessible to the demo user",
            response_model=list[DocumentSummary],
        )
        self.add_api_route(
            "/documents/{document_id}",
            self.read_document,
            methods=["GET"],
            summary="Read an authorized document",
            response_model=DocumentResponse,
        )

    def list_documents(self, principal: PrincipalDep, service: ServiceDep) -> list[DocumentSummary]:
        """List document metadata accessible to the authenticated document identity.

        Results are filtered by organization, workspace, classification,
        department and project. Document text is not included in the listing.
        """
        try:
            return service.list_documents(principal)
        except AuthorizationDenied as exc:
            raise HTTPException(status_code=403, detail="document listing denied") from exc

    def read_document(
        self, document_id: str, principal: PrincipalDep, service: ServiceDep
    ) -> DocumentResponse:
        """Return a document and its text chunks when the identity is authorized.

        A missing or inaccessible document returns the same 404 response. Access
        is checked before its text chunks are retrieved, and decisions are audited.
        """
        try:
            return service.read_document(document_id, principal)
        except DocumentNotFound as exc:
            raise HTTPException(status_code=404, detail="document not found") from exc


router = DocumentController()
read_document = router.read_document
list_documents = router.list_documents

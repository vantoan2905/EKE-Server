"""HTTP controller for document access."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from eke_ops.modules.knowledge.dto import DocumentResponse, DocumentSummary
from eke_ops.modules.users.controller import get_demo_principal
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal
from eke_ops.api.dependencies import get_document_service
from eke_ops.modules.knowledge.service import DocumentService, DocumentNotFound

ServiceDep = Annotated[DocumentService, Depends(get_document_service)]

router = APIRouter(tags=["Documents"])
PrincipalDep = Annotated[Principal, Depends(get_demo_principal)]


@router.get("/documents", summary="List documents accessible to the demo user", response_model=list[DocumentSummary])
def list_documents(principal: PrincipalDep, service: ServiceDep) -> list[DocumentSummary]:
    """List document metadata accessible to the authenticated document identity.

    Results are filtered by organization, workspace, classification,
    department and project. Document text is not included in the listing.
    """
    try:
        return service.list_documents(principal)
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail="document listing denied") from exc


@router.get("/documents/{document_id}", summary="Read an authorized document", response_model=DocumentResponse)
def read_document(document_id: str, principal: PrincipalDep, service: ServiceDep) -> DocumentResponse:
    """Return a document and its text chunks when the identity is authorized.

    A missing or inaccessible document returns the same 404 response. Access
    is checked before its text chunks are retrieved, and decisions are audited.
    """
    try:
        return service.read_document(document_id, principal)
    except DocumentNotFound as exc:
        raise HTTPException(status_code=404, detail="document not found") from exc

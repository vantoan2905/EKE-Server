"""HTTP controller for document access."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from eke_ops.api.dto import DocumentResponse, DocumentSummary
from eke_ops.modules.user.controller import get_demo_principal
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal
from eke_ops.modules.knowledge import service

router = APIRouter(tags=["Documents"])
PrincipalDep = Annotated[Principal, Depends(get_demo_principal)]


@router.get("/documents", summary="List documents accessible to the demo user", response_model=list[DocumentSummary])
def list_documents(principal: PrincipalDep) -> list[DocumentSummary]:
    try:
        return service.list_documents(principal)
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail="document listing denied") from exc


@router.get("/documents/{document_id}", summary="Read an authorized document", response_model=DocumentResponse)
def read_document(document_id: str, principal: PrincipalDep) -> DocumentResponse:
    try:
        return service.read_document(document_id, principal)
    except service.DocumentNotFound as exc:
        raise HTTPException(status_code=404, detail="document not found") from exc

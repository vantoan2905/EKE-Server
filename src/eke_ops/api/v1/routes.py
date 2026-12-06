"""Version 1 routes for system health and documents."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import literal, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from eke_ops.api.dto import DocumentChunk, DocumentResponse, DocumentSummary, HealthResponse
from eke_ops.infrastructure.auth.accounts import router as accounts_router
from eke_ops.infrastructure.auth.demo import get_demo_principal
from eke_ops.infrastructure.auth.guard import public
from eke_ops.infrastructure.db.models import Document, DocumentChunkRow, Workspace
from eke_ops.infrastructure.db.session import engine
from eke_ops.modules.identity.audit import record_decision
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal, authorize
from eke_ops.modules.knowledge.dto import DocumentAccess, DocumentScope

router = APIRouter()
router.include_router(accounts_router)

@router.get(
    "/health",
    tags=["System"],
    summary="Check API and database health",
    response_model=HealthResponse,
    responses={503: {"description": "PostgreSQL is unavailable"}},
)
@public
def health() -> HealthResponse:
    """Return healthy only when PostgreSQL accepts a query."""
    try:
        with engine.connect() as connection:
            connection.execute(select(literal(1)))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="database unavailable") from exc
    return HealthResponse(status="ok", database="ok")


PrincipalDep = Annotated[Principal, Depends(get_demo_principal)]


@authorize("document:read")
def document_summary(principal: Principal, document: DocumentAccess) -> DocumentSummary:
    return DocumentSummary(id=document.id, title=document.title, version=document.version,
                           classification=document.classification)


@authorize("document:read")
def document_chunks(principal: Principal, document: DocumentAccess, session: Session) -> list[DocumentChunk]:
    rows = session.scalars(select(DocumentChunkRow).where(
        DocumentChunkRow.document_id == document.id
    ).order_by(DocumentChunkRow.id))
    return [DocumentChunk(id=chunk.id, text=chunk.text) for chunk in rows]


@authorize("document:read")
def require_document_listing(principal: Principal, resource: DocumentScope) -> None:
    pass


def _document_access(document: Document, workspace_organization_id: str) -> DocumentAccess:
    return DocumentAccess(id=document.id, title=document.title, version=document.version,
                          classification=document.classification, organization_id=document.organization_id,
                          workspace_organization_id=workspace_organization_id,
                          departments=tuple(document.departments or ()), projects=tuple(document.projects or ()))


@router.get("/documents", tags=["Documents"], summary="List documents accessible to the demo user", response_model=list[DocumentSummary])
def list_documents(principal: PrincipalDep) -> list[DocumentSummary]:
    try:
        require_document_listing(principal, DocumentScope(
            organization_id=principal.organization_id,
            workspace_organization_id=principal.organization_id,
        ))
    except AuthorizationDenied as exc:
        record_decision(principal, "document:read", "document_list", None, False, exc.reason)
        raise HTTPException(status_code=403, detail="document listing denied") from exc
    with Session(engine) as session:
        documents = session.execute(
            select(Document, Workspace.organization_id).join(Workspace, Workspace.id == Document.workspace_id)
            .where(Document.organization_id == principal.organization_id).order_by(Document.id)
        ).all()
        documents = [_document_access(document, workspace_org) for document, workspace_org in documents]
    visible = []
    for doc in documents:
        try:
            visible.append(document_summary(principal, doc))
        except AuthorizationDenied:
            continue
    record_decision(principal, "document:read", "document_list", None, True, "filtered")
    return visible


@router.get("/documents/{document_id}", tags=["Documents"], summary="Read an authorized document", response_model=DocumentResponse)
def read_document(document_id: str, principal: PrincipalDep) -> DocumentResponse:
    with Session(engine) as session:
        row = session.execute(
            select(Document, Workspace.organization_id).join(Workspace, Workspace.id == Document.workspace_id)
            .where(Document.id == document_id)
        ).first()
        if row is None:
            raise HTTPException(status_code=404, detail="document not found")
        document = _document_access(*row)
        try:
            chunks = document_chunks(principal, document, session)
        except AuthorizationDenied as exc:
            record_decision(principal, "document:read", "document", document_id, False, exc.reason)
            raise HTTPException(status_code=404, detail="document not found") from exc
    record_decision(principal, "document:read", "document", document_id, True, "allowed")
    return DocumentResponse(id=document.id, title=document.title, version=document.version,
                            classification=document.classification, chunks=chunks)

"""HTTP entry point for EKE Ops."""

from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.openapi.utils import get_openapi
from fastapi.routing import APIRoute
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import literal, select
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from eke_ops.api.dto import DocumentChunk, DocumentResponse, DocumentSummary, HealthResponse
from eke_ops.modules.knowledge.dto import DocumentAccess, DocumentScope
from eke_ops.infrastructure.db.session import engine
from eke_ops.infrastructure.db.models import Document, DocumentChunkRow, Workspace
from eke_ops.infrastructure.auth.demo import get_demo_principal
from eke_ops.infrastructure.auth.accounts import router as accounts_router
from eke_ops.infrastructure.auth.guard import authenticate, public
from eke_ops.core.config import settings
from eke_ops.modules.identity.audit import record_decision
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal, authorize

app = FastAPI(
    dependencies=[Depends(authenticate)],
    title="EKE Ops API",
    description=(
        "Enterprise Knowledge EvalOps API. Document reads use a server-assigned "
        "demo identity and enforce organization, workspace, department, "
        "project, and classification rules. Set ENABLE_DEMO_AUTH=true for local use."
    ),
    version="0.1.0",
    swagger_ui_parameters={"docExpansion": "list", "displayRequestDuration": True, "filter": True},
)
app.include_router(accounts_router)
origins = [origin.strip() for origin in settings.cors_allowed_origins.split(",") if origin.strip()]
if origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )


def custom_openapi() -> dict:
    if not app.openapi_schema:
        schema = get_openapi(title=app.title, version=app.version, description=app.description, routes=app.routes)
        def mark_public(routes, prefix=""):
            for route in routes:
                if isinstance(route, APIRoute) and getattr(route.endpoint, "__public__", False):
                    for method in route.methods:
                        operation = schema.get("paths", {}).get(prefix + route.path_format, {}).get(method.lower())
                        if operation is not None:
                            operation.pop("security", None)
                elif hasattr(route, "original_router"):
                    mark_public(route.original_router.routes, prefix + route.include_context.prefix)
        mark_public(app.routes)
        app.openapi_schema = schema
    return app.openapi_schema


app.openapi = custom_openapi


@app.get("/", include_in_schema=False)
@public
def swagger_home() -> RedirectResponse:
    """Open the interactive API documentation from the root URL."""
    return RedirectResponse(url="/docs")

@app.get(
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


@app.get("/documents", tags=["Documents"], summary="List documents accessible to the demo user", response_model=list[DocumentSummary])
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


@app.get("/documents/{document_id}", tags=["Documents"], summary="Read an authorized document", response_model=DocumentResponse)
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

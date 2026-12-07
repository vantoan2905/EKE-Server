"""Document use cases; authorization precedes access to text."""
from sqlalchemy.orm import Session

from eke_ops.api.dto import DocumentChunk, DocumentResponse, DocumentSummary
from eke_ops.modules.identity.audit import record_decision
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal, authorize
from eke_ops.modules.knowledge.dto import DocumentAccess, DocumentScope
from eke_ops.modules.knowledge import repository


class DocumentNotFound(Exception):
    pass


@authorize("document:read")
def document_summary(principal: Principal, document: DocumentAccess) -> DocumentSummary:
    return DocumentSummary(id=document.id, title=document.title, version=document.version,
                           classification=document.classification)


@authorize("document:read")
def document_chunks(principal: Principal, document: DocumentAccess, repo: repository.DocumentRepository) -> list[DocumentChunk]:
    return [DocumentChunk(id=chunk_id, text=text) for chunk_id, text in repo.chunks(document.id)]


@authorize("document:read")
def require_document_listing(principal: Principal, resource: DocumentScope) -> None:
    pass


def list_documents(principal: Principal) -> list[DocumentSummary]:
    try:
        require_document_listing(principal, DocumentScope(principal.organization_id, principal.organization_id))
    except AuthorizationDenied as exc:
        record_decision(principal, "document:read", "document_list", None, False, exc.reason)
        raise
    with Session(repository.engine) as session:
        documents = repository.DocumentRepository(session).list_for_organization(principal.organization_id)
    visible = []
    for document in documents:
        try:
            visible.append(document_summary(principal, document))
        except AuthorizationDenied:
            continue
    record_decision(principal, "document:read", "document_list", None, True, "filtered")
    return visible


def read_document(document_id: str, principal: Principal) -> DocumentResponse:
    with Session(repository.engine) as session:
        repo = repository.DocumentRepository(session)
        document = repo.get(document_id)
        if document is None:
            raise DocumentNotFound()
        try:
            chunks = document_chunks(principal, document, repo)
        except AuthorizationDenied as exc:
            record_decision(principal, "document:read", "document", document_id, False, exc.reason)
            raise DocumentNotFound() from exc
    record_decision(principal, "document:read", "document", document_id, True, "allowed")
    return DocumentResponse(id=document.id, title=document.title, version=document.version,
                            classification=document.classification, chunks=chunks)

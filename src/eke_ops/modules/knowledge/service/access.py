from eke_ops.modules.identity.dto import DocumentScope
from eke_ops.modules.identity.policy import Principal, authorize
from eke_ops.modules.knowledge.dto import (
    DocumentAccess,
    DocumentChunk,
    DocumentSummary,
)
from eke_ops.modules.knowledge.ports import DocumentReader


@authorize("document:read")
def document_summary(principal: Principal, document: DocumentAccess) -> DocumentSummary:
    return DocumentSummary(
        id=document.id,
        title=document.title,
        version=document.version,
        classification=document.classification,
    )


@authorize("document:read")
def document_chunks(
    principal: Principal, document: DocumentAccess, repo: DocumentReader
) -> list[DocumentChunk]:
    return [DocumentChunk(id=chunk_id, text=text) for chunk_id, text in repo.chunks(document.id)]


@authorize("document:read")
def require_document_listing(principal: Principal, resource: DocumentScope) -> None:
    pass

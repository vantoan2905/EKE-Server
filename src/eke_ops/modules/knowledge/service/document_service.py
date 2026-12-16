from eke_ops.modules.identity.dto import DocumentScope
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal
from eke_ops.modules.identity.ports import AuditDecision
from eke_ops.modules.knowledge.dto import DocumentResponse, DocumentSummary
from eke_ops.modules.knowledge.ports import OpenDocuments

from .access import document_chunks, document_summary, require_document_listing
from .document_not_found import DocumentNotFound


class DocumentService:
    def __init__(self, open_documents: OpenDocuments, audit: AuditDecision) -> None:
        self.open_documents = open_documents
        self.audit = audit

    def list_documents(self, principal: Principal) -> list[DocumentSummary]:
        try:
            require_document_listing(
                principal, DocumentScope(principal.organization_id, principal.organization_id)
            )
        except AuthorizationDenied as exc:
            self.audit(principal, "document:read", "document_list", None, False, exc.reason)
            raise
        with self.open_documents() as repo:
            documents = repo.list_for_organization(principal.organization_id)
        visible = []
        for document in documents:
            try:
                visible.append(document_summary(principal, document))
            except AuthorizationDenied:
                continue
        self.audit(principal, "document:read", "document_list", None, True, "filtered")
        return visible

    def read_document(self, document_id: str, principal: Principal) -> DocumentResponse:
        with self.open_documents() as repo:
            document = repo.get(document_id)
            if document is None:
                raise DocumentNotFound()
            try:
                chunks = document_chunks(principal, document, repo)
            except AuthorizationDenied as exc:
                self.audit(principal, "document:read", "document", document_id, False, exc.reason)
                raise DocumentNotFound() from exc
        self.audit(principal, "document:read", "document", document_id, True, "allowed")
        return DocumentResponse(
            id=document.id,
            title=document.title,
            version=document.version,
            classification=document.classification,
            chunks=chunks,
        )

from collections.abc import Callable
from typing import BinaryIO

from eke_ops.modules.identity.dto import DocumentScope
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal, check_authorization
from eke_ops.modules.identity.ports import AuditDecision
from eke_ops.modules.knowledge.dto.document_create import DocumentCreate
from eke_ops.modules.knowledge.dto.document_metadata import DocumentMetadata
from eke_ops.modules.knowledge.dto.library_document import LibraryDocument
from eke_ops.modules.knowledge.dto.library_page import LibraryPage
from eke_ops.modules.knowledge.dto.library_query import LibraryQuery
from eke_ops.modules.knowledge.dto.processing_job import ProcessingJob
from eke_ops.modules.knowledge.library_ports import OpenLibrary
from eke_ops.modules.ocr.ocr_run_store import OCRRunStore

from .document_not_found import DocumentNotFound
from .library_access import authorized_document, require_current_principal
from .stage_document import stage_document


class LibraryService:
    def __init__(
        self,
        open_library: OpenLibrary,
        audit: AuditDecision,
        default_engine: str,
        runs: OCRRunStore | None = None,
        on_change: Callable[[str], None] | None = None,
    ) -> None:
        self.open_library = open_library
        self.audit = audit
        self.default_engine = default_engine
        self.runs = runs
        self.on_change = on_change or (lambda _document_id: None)

    def search(self, principal: Principal, query: LibraryQuery) -> LibraryPage:
        with self.open_library() as repo:
            require_current_principal(repo, principal)
            resources = {}
            for document in repo.list_for_organization(principal.organization_id):
                if check_authorization(principal, "document:search", document)[0]:
                    resources[document.id] = document
            documents, total = repo.catalog(set(resources), query)
            for document in documents:
                self._capabilities(document, principal, resources[document.id])
        self.audit(principal, "document:search", "library", None, True, "filtered")
        return LibraryPage(documents=documents, total=total)

    def get(self, principal: Principal, document_id: str) -> LibraryDocument:
        with self.open_library() as repo:
            resource = authorized_document(
                repo, principal, document_id, "document:read", self.audit
            )
            result = repo.library_document(document_id)
            self._capabilities(result, principal, resource)
        self.audit(principal, "document:read", "document", document_id, True, "allowed")
        return result

    @staticmethod
    def _capabilities(document: LibraryDocument, principal: Principal, resource) -> None:
        document.can_write = check_authorization(principal, "document:write", resource)[0]
        document.can_manage_access = check_authorization(
            principal, "document:access:manage", resource
        )[0]
        if not document.can_write and document.latest_status != "ready":
            document.latest_version_id = document.current_version_id
            document.latest_status = "ready" if document.current_version_id else None

    def create(
        self,
        principal: Principal,
        metadata: DocumentCreate,
        source: BinaryIO | None,
        filename: str | None,
        account_id: str | None = None,
    ) -> ProcessingJob:
        with self.open_library() as repo:
            require_current_principal(repo, principal)
            workspace_org = repo.workspace(metadata.workspace_id)
            if workspace_org != principal.organization_id:
                raise DocumentNotFound()
            scope = DocumentScope(
                principal.organization_id,
                workspace_org,
                metadata.classification,
                tuple(metadata.departments),
                tuple(metadata.projects),
            )
            allowed, reason = check_authorization(principal, "document:ingest", scope)
            if allowed and (
                not set(metadata.departments) <= principal.departments
                or not set(metadata.projects) <= principal.projects
            ):
                allowed, reason = False, "scope_denied"
            if not allowed:
                self.audit(
                    principal, "document:ingest", "workspace", metadata.workspace_id, False, reason
                )
                raise AuthorizationDenied(reason)
            precomputed = None
            if metadata.ocr_run_id:
                existing = (
                    self.runs.load(account_id, metadata.ocr_run_id)
                    if self.runs and account_id
                    else None
                )
                if existing is None:
                    raise DocumentNotFound()
                staged, precomputed = existing
            elif source is not None:
                staged = stage_document(source, filename)
            else:
                raise ValueError("Document source required")
            document_id = repo.create_document(principal, metadata)
            result = repo.create_version(
                document_id,
                principal,
                staged,
                metadata.engine or self.default_engine,
                metadata.extract_fields,
                metadata.review_markdown,
            )
            if precomputed:
                result = repo.stage_precomputed(result, precomputed)
        self.audit(principal, "document:ingest", "document", document_id, True, "queued")
        return result

    def update(
        self, principal: Principal, document_id: str, metadata: DocumentMetadata
    ) -> LibraryDocument:
        with self.open_library() as repo:
            resource = authorized_document(
                repo, principal, document_id, "document:write", self.audit, for_update=True
            )
            repo.update_metadata(document_id, metadata)
            result = repo.library_document(document_id)
            self._capabilities(result, principal, resource)
        self.audit(principal, "document:write", "document", document_id, True, "updated")
        return result

    def archive(self, principal: Principal, document_id: str) -> None:
        with self.open_library() as repo:
            authorized_document(
                repo, principal, document_id, "document:archive", self.audit, for_update=True
            )
            repo.archive(document_id)
        self.audit(principal, "document:archive", "document", document_id, True, "archived")
        self.on_change(document_id)

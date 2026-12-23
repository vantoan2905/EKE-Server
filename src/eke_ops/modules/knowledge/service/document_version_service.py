from collections.abc import Callable
from typing import BinaryIO

from eke_ops.modules.identity.policy import AuthorizationDenied, Principal, check_authorization
from eke_ops.modules.identity.ports import AuditDecision
from eke_ops.modules.knowledge.dto.processing_job import ProcessingJob
from eke_ops.modules.knowledge.dto.version_access import VersionAccess
from eke_ops.modules.knowledge.dto.version_detail import VersionDetail
from eke_ops.modules.knowledge.dto.version_review import VersionReview
from eke_ops.modules.knowledge.dto.version_summary import VersionSummary
from eke_ops.modules.knowledge.library_ports import OpenLibrary

from .document_conflict import DocumentConflict
from .document_input import DocumentInput
from .document_not_found import DocumentNotFound
from .library_access import authorized_document
from .stage_document import stage_document
from .version_access import revision_scope


class DocumentVersionService:
    def __init__(
        self,
        open_library: OpenLibrary,
        audit: AuditDecision,
        default_engine: str,
        on_change: Callable[[str], None] | None = None,
    ) -> None:
        self.open_library = open_library
        self.audit = audit
        self.default_engine = default_engine
        # Called after commit when a document's searchable text changes.
        self.on_change = on_change or (lambda _document_id: None)

    def _allowed(
        self, principal: Principal, resource, version: VersionAccess, current_id: str | None
    ) -> bool:
        action = "document:read" if version.summary.status == "ready" else "document:write"
        if not check_authorization(principal, action, resource)[0]:
            return False
        if version.summary.id == current_id:
            return True
        historical = revision_scope(
            resource, version.classification, version.departments, version.projects
        )
        return check_authorization(principal, action, historical)[0]

    def _version(self, repo, principal: Principal, resource, version_id: str) -> VersionAccess:
        version = repo.version_access(resource.id, version_id)
        if version is None or not self._allowed(
            principal, resource, version, repo.library_document(resource.id).current_version_id
        ):
            self.audit(principal, "document:read", "version", version_id, False, "version_denied")
            raise DocumentNotFound()
        return version

    def list(self, principal: Principal, document_id: str) -> list[VersionSummary]:
        with self.open_library() as repo:
            resource = authorized_document(
                repo, principal, document_id, "document:read", self.audit
            )
            current = repo.library_document(document_id).current_version_id
            result = [
                version.summary
                for version in repo.versions(document_id)
                if self._allowed(principal, resource, version, current)
            ]
        self.audit(principal, "document:read", "version_history", document_id, True, "filtered")
        return result

    def detail(self, principal: Principal, document_id: str, version_id: str) -> VersionDetail:
        with self.open_library() as repo:
            resource = authorized_document(
                repo, principal, document_id, "document:read", self.audit
            )
            version = self._version(repo, principal, resource, version_id)
            result = repo.version_detail(version)
            result.can_write = check_authorization(principal, "document:write", resource)[0]
        self.audit(principal, "document:read", "version", version_id, True, "allowed")
        return result

    def create(
        self,
        principal: Principal,
        document_id: str,
        source: BinaryIO,
        filename: str | None,
        engine: str | None,
        extract_fields: bool,
    ) -> ProcessingJob:
        with self.open_library() as repo:
            authorized_document(
                repo, principal, document_id, "document:version", self.audit, for_update=True
            )
            result = repo.create_version(
                document_id,
                principal,
                stage_document(source, filename),
                engine or self.default_engine,
                extract_fields,
            )
        self.audit(principal, "document:version", "version", result.version_id, True, "queued")
        return result

    def review(
        self, principal: Principal, document_id: str, version_id: str, review: VersionReview
    ) -> VersionDetail:
        with self.open_library() as repo:
            resource = authorized_document(
                repo, principal, document_id, "document:write", self.audit, for_update=True
            )
            version = self._version(repo, principal, resource, version_id)
            if version.summary.status != "review" or version.summary.revision != review.revision:
                raise DocumentConflict("Revision changed or is immutable")
            if review.reviewed_values and len(review.reviewed_values) != len(
                repo.version_detail(version).fields
            ):
                raise ValueError("Reviewed field count does not match extraction")
            repo.review(version_id, review)
        self.audit(principal, "document:write", "version", version_id, True, "reviewed")
        return self.detail(principal, document_id, version_id)

    def publish(
        self, principal: Principal, document_id: str, version_id: str, revision: int
    ) -> VersionDetail:
        with self.open_library() as repo:
            resource = authorized_document(
                repo, principal, document_id, "document:publish", self.audit, for_update=True
            )
            version = self._version(repo, principal, resource, version_id)
            if (
                version.summary.status != "review"
                or version.summary.revision != revision
                or version.summary.parent_id
                != repo.library_document(document_id).current_version_id
            ):
                raise DocumentConflict("Revision changed or another version was published")
            self._require_publication_scope(resource, version)
            if not repo.version_detail(version).markdown.strip():
                raise ValueError("A published document must contain text")
            repo.publish(document_id, version_id)
        self.audit(principal, "document:publish", "version", version_id, True, "published")
        self.on_change(document_id)
        return self.detail(principal, document_id, version_id)

    @staticmethod
    def _require_publication_scope(resource, version: VersionAccess) -> None:
        if version.classification == "confidential" and resource.classification != "confidential":
            raise AuthorizationDenied("classification_denied")
        for actual, original in (
            (resource.departments, version.departments),
            (resource.projects, version.projects),
        ):
            if original and (not actual or not set(actual) <= set(original)):
                raise AuthorizationDenied("scope_denied")

    def restore(self, principal: Principal, document_id: str, version_id: str) -> VersionDetail:
        with self.open_library() as repo:
            resource = authorized_document(
                repo, principal, document_id, "document:publish", self.audit, for_update=True
            )
            version = self._version(repo, principal, resource, version_id)
            if version.summary.status != "ready":
                raise DocumentConflict("Only published revisions can be restored")
            self._require_publication_scope(resource, version)
            new_id = repo.copy_version(document_id, version_id, principal)
            repo.publish(document_id, new_id)
        self.audit(principal, "document:publish", "version", new_id, True, "restored")
        self.on_change(document_id)
        return self.detail(principal, document_id, new_id)

    def create_edit(self, principal: Principal, document_id: str, version_id: str) -> VersionDetail:
        with self.open_library() as repo:
            resource = authorized_document(
                repo, principal, document_id, "document:version", self.audit, for_update=True
            )
            version = self._version(repo, principal, resource, version_id)
            if version.summary.status != "ready":
                raise DocumentConflict("Only published revisions can be copied for editing")
            self._require_publication_scope(resource, version)
            new_id = repo.copy_version(document_id, version_id, principal)
        self.audit(principal, "document:version", "version", new_id, True, "draft_created")
        return self.detail(principal, document_id, new_id)

    def artifact(
        self,
        principal: Principal,
        document_id: str,
        version_id: str,
        artifact_id: str | None = None,
    ) -> DocumentInput:
        with self.open_library() as repo:
            resource = authorized_document(
                repo, principal, document_id, "document:read", self.audit
            )
            self._version(repo, principal, resource, version_id)
            artifact = repo.artifact(version_id, artifact_id)
            if artifact is None:
                raise DocumentNotFound()
        self.audit(
            principal, "document:read", "artifact", artifact_id or version_id, True, "allowed"
        )
        return artifact

    def job(
        self, principal: Principal, document_id: str, job_id: str, *, retry: bool = False
    ) -> ProcessingJob:
        with self.open_library() as repo:
            resource = authorized_document(
                repo, principal, document_id, "document:write", self.audit, for_update=retry
            )
            result = repo.job(document_id, job_id)
            if result is None:
                raise DocumentNotFound()
            self._version(repo, principal, resource, result.version_id)
            if retry:
                if result.status != "failed":
                    raise DocumentConflict("Only failed jobs may be retried")
                repo.retry(job_id, principal.user_id)
                result = result.model_copy(update={"status": "queued", "error": None})
        self.audit(
            principal, "document:write", "job", job_id, True, "retried" if retry else "allowed"
        )
        return result

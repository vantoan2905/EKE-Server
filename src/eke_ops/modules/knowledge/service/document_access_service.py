from collections.abc import Callable
from dataclasses import replace

from eke_ops.modules.identity.policy import AuthorizationDenied, Principal, check_authorization
from eke_ops.modules.identity.ports import AuditDecision
from eke_ops.modules.knowledge.dto.document_access import DocumentAccess
from eke_ops.modules.knowledge.dto.document_access_settings import DocumentAccessSettings
from eke_ops.modules.knowledge.ports import OpenDocuments

from .document_not_found import DocumentNotFound


class DocumentAccessService:
    def __init__(
        self,
        open_documents: OpenDocuments,
        audit: AuditDecision,
        on_change: Callable[[str], None] | None = None,
    ) -> None:
        self.open_documents = open_documents
        self.audit = audit
        self.on_change = on_change or (lambda _document_id: None)

    def _require(
        self, principal: Principal, document: DocumentAccess | None, document_id: str
    ) -> None:
        if document is None:
            raise DocumentNotFound()
        allowed, reason = check_authorization(principal, "document:access:manage", document)
        if not allowed:
            self.audit(principal, "document:access:manage", "document", document_id, False, reason)
            if reason in {"tenant_denied", "workspace_denied"}:
                raise DocumentNotFound()
            raise AuthorizationDenied(reason)

    def get(self, principal: Principal, document_id: str) -> DocumentAccessSettings:
        with self.open_documents() as repo:
            if repo.principal(principal.user_id) != principal:
                raise AuthorizationDenied("identity_changed")
            document = repo.get(document_id)
            self._require(principal, document, document_id)
            result = DocumentAccessSettings(
                classification=document.classification,
                departments=list(document.departments),
                projects=list(document.projects),
                restricted_access=document.restricted_access,
                granted_users=list(document.granted_users),
            )
        self.audit(principal, "document:access:manage", "document", document_id, True, "allowed")
        return result

    def update(
        self, principal: Principal, document_id: str, settings: DocumentAccessSettings
    ) -> DocumentAccessSettings:
        with self.open_documents() as repo:
            if repo.principal(principal.user_id) != principal:
                raise AuthorizationDenied("identity_changed")
            document = repo.get(document_id, for_update=True)
            self._require(principal, document, document_id)
            proposed = replace(
                document,
                classification=settings.classification,
                departments=tuple(settings.departments),
                projects=tuple(settings.projects),
            )
            self._require(principal, proposed, document_id)
            if (
                not set(settings.departments) <= principal.departments
                or not set(settings.projects) <= principal.projects
            ):
                self.audit(
                    principal,
                    "document:access:manage",
                    "document",
                    document_id,
                    False,
                    "scope_denied",
                )
                raise AuthorizationDenied("scope_denied")
            if not repo.users_in_organization(
                principal.organization_id, set(settings.granted_users)
            ):
                self.audit(
                    principal,
                    "document:access:manage",
                    "document",
                    document_id,
                    False,
                    "grant_denied",
                )
                raise AuthorizationDenied("grant_denied")
            repo.replace_access(document_id, settings)
        self.audit(principal, "document:access:manage", "document", document_id, True, "updated")
        self.on_change(document_id)
        return settings

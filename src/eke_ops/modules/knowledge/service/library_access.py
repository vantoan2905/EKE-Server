from eke_ops.modules.identity.policy import AuthorizationDenied, Principal, check_authorization
from eke_ops.modules.identity.ports import AuditDecision
from eke_ops.modules.knowledge.dto.document_access import DocumentAccess
from eke_ops.modules.knowledge.library_ports import LibraryStore

from .document_not_found import DocumentNotFound


def require_current_principal(repo: LibraryStore, principal: Principal) -> None:
    if repo.principal(principal.user_id) != principal:
        raise AuthorizationDenied("identity_changed")


def authorized_document(
    repo: LibraryStore,
    principal: Principal,
    document_id: str,
    action: str,
    audit: AuditDecision,
    *,
    for_update: bool = False,
) -> DocumentAccess:
    require_current_principal(repo, principal)
    resource = repo.get(document_id, for_update=for_update)
    if resource is None:
        raise DocumentNotFound()
    allowed, reason = check_authorization(principal, action, resource)
    if not allowed:
        audit(principal, action, "document", document_id, False, reason)
        if (
            action == "document:read"
            or not check_authorization(principal, "document:read", resource)[0]
        ):
            raise DocumentNotFound()
        raise AuthorizationDenied(reason)
    return resource

from dataclasses import replace

from eke_ops.modules.identity.policy import AuthorizationDenied, Principal, check_authorization
from eke_ops.modules.knowledge.dto.document_access import DocumentAccess


def require_action(principal: Principal, action: str, resource: DocumentAccess) -> None:
    allowed, reason = check_authorization(principal, action, resource)
    if not allowed:
        raise AuthorizationDenied(reason)


def revision_scope(
    resource: DocumentAccess, classification: str, departments: list[str], projects: list[str]
) -> DocumentAccess:
    return replace(
        resource,
        classification=classification,
        departments=tuple(departments),
        projects=tuple(projects),
    )

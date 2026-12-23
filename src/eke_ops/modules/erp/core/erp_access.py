from eke_ops.modules.identity.dto import DocumentScope
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal, check_authorization
from eke_ops.modules.identity.ports import AuditDecision


class ErpAccess:
    """Check an ERP permission in the caller's organization; audit denials and changes."""

    def __init__(self, audit: AuditDecision) -> None:
        self.audit = audit

    def allowed(self, principal: Principal, action: str) -> bool:
        scope = DocumentScope(principal.organization_id, principal.organization_id)
        return check_authorization(principal, action, scope)[0]

    def require(
        self, principal: Principal, action: str, resource_type: str, resource_id: str | None = None
    ) -> None:
        scope = DocumentScope(principal.organization_id, principal.organization_id)
        allowed, reason = check_authorization(principal, action, scope)
        if not allowed:
            self.audit(principal, action, resource_type, resource_id, False, reason)
            raise AuthorizationDenied(reason)

    def record(
        self, principal: Principal, action: str, resource_type: str, resource_id: str, reason: str
    ) -> None:
        self.audit(principal, action, resource_type, resource_id, True, reason)

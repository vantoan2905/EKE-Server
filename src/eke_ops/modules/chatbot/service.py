"""Authorize and audit questions answered by the configured workflow."""

from collections.abc import Callable

from eke_ops.modules.chatbot.dto import AskRequest, AskResponse
from eke_ops.modules.identity.dto import DocumentScope
from eke_ops.modules.identity.policy import (
    AuthorizationDenied,
    Principal,
    require_authorization,
)
from eke_ops.modules.identity.ports import AuditDecision


class ChatService:
    def __init__(
        self,
        answer: Callable[[Principal, AskRequest], AskResponse],
        audit: AuditDecision,
        verify: Callable[[Principal, AskResponse], bool] | None = None,
    ) -> None:
        self.answer = answer
        self.audit = audit
        self.verify = verify

    def ask(self, principal: Principal, request: AskRequest) -> AskResponse:
        scope = DocumentScope(principal.organization_id, principal.organization_id)
        try:
            require_authorization(principal, "document:read", scope)
        except AuthorizationDenied as exc:
            self.audit(principal, "document:read", "search", None, False, exc.reason)
            raise
        response = self.answer(principal, request)
        if self.verify and not self.verify(principal, response):
            self.audit(principal, "document:read", "search", None, False, "access_changed")
            raise AuthorizationDenied("access_changed")
        self.audit(principal, "document:read", "search", None, True, "filtered")
        return response

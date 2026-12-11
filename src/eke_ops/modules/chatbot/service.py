"""Authorize and audit questions answered by the configured workflow."""
from collections.abc import Callable
from dataclasses import dataclass

from eke_ops.modules.chatbot.dto import AskRequest, AskResponse
from eke_ops.modules.identity.dto import DocumentScope
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal, check_authorization
from eke_ops.modules.identity.ports import AuditDecision


@dataclass(frozen=True)
class ChatService:
    answer: Callable[[Principal, AskRequest], AskResponse]
    audit: AuditDecision

    def ask(self, principal: Principal, request: AskRequest) -> AskResponse:
        scope = DocumentScope(principal.organization_id, principal.organization_id)
        allowed, reason = check_authorization(principal, "document:read", scope)
        if not allowed:
            self.audit(principal, "document:read", "search", None, False, reason)
            raise AuthorizationDenied(reason)
        response = self.answer(principal, request)
        self.audit(principal, "document:read", "search", None, True, "filtered")
        return response

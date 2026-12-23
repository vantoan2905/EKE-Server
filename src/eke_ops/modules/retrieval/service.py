"""Authorize and audit search requests across the configured retrievers."""

from collections.abc import Callable, Mapping

from eke_ops.modules.identity.dto import DocumentScope
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal, require_authorization
from eke_ops.modules.identity.ports import AuditDecision
from eke_ops.modules.retrieval.ports import Retriever, SearchHit, SearchRequest

from .retriever_unavailable import RetrieverUnavailable


class SearchService:
    def __init__(
        self,
        retrievers: Callable[[], Mapping[str, Retriever]],
        default: str,
        audit: AuditDecision,
    ) -> None:
        self.retrievers = retrievers
        self.default = default
        self.audit = audit

    def search(
        self, principal: Principal, request: SearchRequest, retriever: str | None = None
    ) -> tuple[str, list[SearchHit]]:
        """Return hits from one retriever. Audit events never contain the query text."""
        scope = DocumentScope(principal.organization_id, principal.organization_id)
        try:
            require_authorization(principal, "document:read", scope)
        except AuthorizationDenied as exc:
            self.audit(principal, "document:read", "search", None, False, exc.reason)
            raise
        name = retriever or self.default
        selected = self.retrievers().get(name)
        if selected is None:
            raise RetrieverUnavailable(f"{name} retrieval is not configured")
        hits = selected.search(request)
        self.audit(principal, "document:read", "search", None, True, f"filtered:{name}")
        return name, hits

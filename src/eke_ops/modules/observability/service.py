"""Trace access: your own traces, or the organization's with `trace:read`, redacted."""

from collections.abc import Callable
from dataclasses import replace

from eke_ops.modules.identity.dto import DocumentScope
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal, check_authorization
from eke_ops.modules.identity.ports import AuditDecision

from .trace_not_found import TraceNotFound
from .trace_record import TraceRecord
from .trace_repository import TraceRepository

REDACTED = "[redacted]"


class TraceService:
    def __init__(
        self,
        store: TraceRepository,
        readable_chunks: Callable[[Principal], frozenset[str]],
        audit: AuditDecision,
    ) -> None:
        self.store = store
        self.readable_chunks = readable_chunks
        self.audit = audit

    def _can_read_organization(self, principal: Principal) -> bool:
        scope = DocumentScope(principal.organization_id, principal.organization_id)
        return check_authorization(principal, "trace:read", scope)[0]

    def _scope(self, principal: Principal, organization: bool) -> str | None:
        """Return the user filter; organization-wide access needs `trace:read`."""
        if not organization:
            return principal.user_id
        if not self._can_read_organization(principal):
            self.audit(principal, "trace:read", "trace", None, False, "role_denied")
            raise AuthorizationDenied("role_denied")
        self.audit(principal, "trace:read", "trace", None, True, "organization")
        return None

    def redact(self, principal: Principal, trace: TraceRecord, readable: frozenset[str]):
        """Hide another user's question and queries, and chunks the viewer may not read.

        Hidden chunk IDs are replaced, so counts stay visible without revealing
        which restricted chunks a colleague retrieved.
        """
        own = trace.user_id == principal.user_id
        if own:
            return trace

        def chunks(ids: tuple[str, ...]) -> tuple[str, ...]:
            return tuple(chunk if chunk in readable else REDACTED for chunk in ids)

        return replace(
            trace,
            question=REDACTED,
            chunk_ids=chunks(trace.chunk_ids),
            cited_chunk_ids=chunks(trace.cited_chunk_ids),
            steps=tuple(
                {**step, **({"query": REDACTED} if step.get("query") else {})}
                for step in trace.steps
            ),
        )

    def list(
        self,
        principal: Principal,
        organization: bool = False,
        kind: str | None = None,
        limit: int = 50,
    ) -> list[TraceRecord]:
        user_id = self._scope(principal, organization)
        traces = self.store.list(principal.organization_id, user_id, kind, limit)
        readable = self.readable_chunks(principal) if organization else frozenset()
        return [self.redact(principal, trace, readable) for trace in traces]

    def get(self, principal: Principal, trace_id: str) -> TraceRecord:
        trace = self.store.get(trace_id)
        if trace is None or trace.organization_id != principal.organization_id:
            raise TraceNotFound()
        if trace.user_id != principal.user_id:
            if not self._can_read_organization(principal):
                self.audit(principal, "trace:read", "trace", trace_id, False, "role_denied")
                raise TraceNotFound()
            self.audit(principal, "trace:read", "trace", trace_id, True, "organization")
        return self.redact(principal, trace, self.readable_chunks(principal))

    def summary(self, principal: Principal, organization: bool = False, hours: int = 24) -> dict:
        user_id = self._scope(principal, organization)
        return {
            "scope": "organization" if user_id is None else "user",
            **self.store.summary(principal.organization_id, user_id, hours),
        }

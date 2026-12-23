"""Trace and observability HTTP API."""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from eke_ops.api.dependencies import get_trace_service
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal
from eke_ops.modules.users.controller import get_demo_principal

from .dto import TraceResponse
from .service import TraceService
from .trace_not_found import TraceNotFound

ServiceDep = Annotated[TraceService, Depends(get_trace_service)]
PrincipalDep = Annotated[Principal, Depends(get_demo_principal)]
Scope = Annotated[
    Literal["mine", "organization"],
    Query(description="organization requires the trace:read permission"),
]


class TraceController(APIRouter):
    def __init__(self) -> None:
        super().__init__(tags=["Observability"])
        self.add_api_route(
            "/traces",
            self.list_traces,
            methods=["GET"],
            response_model=list[TraceResponse],
            summary="List recent search, chat and agent traces",
        )
        self.add_api_route(
            "/traces/{trace_id}",
            self.get_trace,
            methods=["GET"],
            response_model=TraceResponse,
            summary="Show one trace",
        )
        self.add_api_route(
            "/observability/summary",
            self.summary,
            methods=["GET"],
            summary="Summarize requests, latency, tokens and access denials",
        )

    def list_traces(
        self,
        principal: PrincipalDep,
        service: ServiceDep,
        scope: Scope = "mine",
        kind: Literal["search", "chat", "agent"] | None = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
    ) -> list[TraceResponse]:
        """List your traces, or your organization's with `scope=organization`.

        Another user's question and queries are redacted, and so are chunk IDs
        you may not read. Traces never contain document text.
        """
        try:
            traces = service.list(principal, scope == "organization", kind, limit)
        except AuthorizationDenied as exc:
            raise HTTPException(403, "trace access denied") from exc
        return [TraceResponse.of(trace) for trace in traces]

    def get_trace(
        self, trace_id: str, principal: PrincipalDep, service: ServiceDep
    ) -> TraceResponse:
        """Show a trace you own, or one in your organization with `trace:read`."""
        try:
            return TraceResponse.of(service.get(principal, trace_id))
        except TraceNotFound as exc:
            raise HTTPException(404, "Not found") from exc

    def summary(
        self,
        principal: PrincipalDep,
        service: ServiceDep,
        scope: Scope = "mine",
        hours: Annotated[int, Query(ge=1, le=720)] = 24,
    ) -> dict[str, Any]:
        """Per-kind request counts, errors, p50 and p95 latency, tokens and denial reasons."""
        try:
            return service.summary(principal, scope == "organization", hours)
        except AuthorizationDenied as exc:
            raise HTTPException(403, "trace access denied") from exc


router = TraceController()

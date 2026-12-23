"""Authorize, run and audit the knowledge agent."""

from collections.abc import Callable

from eke_ops.modules.chatbot.answer_model_unavailable import AnswerModelUnavailable
from eke_ops.modules.chatbot.dto import AskResponse
from eke_ops.modules.identity.dto import DocumentScope
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal, require_authorization
from eke_ops.modules.identity.ports import AuditDecision
from eke_ops.modules.observability.tracer import no_trace

from .dto import AgentAskRequest, AgentAskResponse, AgentStepResponse
from .knowledge import KnowledgeAgent, to_ask_response


class AgentService:
    def __init__(
        self,
        build: Callable[[str | None, str, int], KnowledgeAgent | None],
        audit: AuditDecision,
        verify: Callable[[Principal, AskResponse], bool],
        trace=no_trace,
    ) -> None:
        self.build = build
        self.audit = audit
        self.verify = verify
        self.trace = trace

    def ask(self, principal: Principal, request: AgentAskRequest) -> AgentAskResponse:
        with self.trace(principal, "agent", request.question) as span:
            scope = DocumentScope(principal.organization_id, principal.organization_id)
            try:
                require_authorization(principal, "document:read", scope)
            except AuthorizationDenied as exc:
                self.audit(principal, "document:read", "agent", None, False, exc.reason)
                raise
            agent = self.build(request.retriever, request.planner, request.max_tool_calls)
            if agent is None:
                raise AnswerModelUnavailable(f"{request.planner} planner is not configured")
            result = agent.run(principal, request.question, request.top_k)
            response = to_ask_response(result, f"agent:{result.planner}")
            # Recheck citations against current access, as chat does.
            if response.citations and not self.verify(principal, response):
                self.audit(principal, "document:read", "agent", None, False, "access_changed")
                raise AuthorizationDenied("access_changed")
            self.audit(principal, "document:read", "agent", None, True, result.terminated)
            span.retriever = request.retriever
            span.answer_mode = response.answer_mode
            span.terminated = result.terminated
            span.chunk_ids = list(result.evidence_chunk_ids)
            span.cited_chunk_ids = [citation.chunk_id for citation in response.citations]
            span.steps = [
                {
                    "action": step.action,
                    "query": step.query,
                    "refs": list(step.refs),
                    "error": step.error,
                }
                for step in result.steps
                if step.action != "finish"
            ]
            return AgentAskResponse(
                **response.model_dump(),
                terminated=result.terminated,
                steps=[
                    AgentStepResponse(
                        action=step.action,
                        query=step.query,
                        document_id=step.document_id,
                        refs=list(step.refs),
                        error=step.error,
                    )
                    for step in result.steps
                ],
            )

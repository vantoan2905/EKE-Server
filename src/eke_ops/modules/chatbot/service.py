"""Application service for the authorized RAG workflow."""
from eke_ops.modules.agents.rag import build_rag_graph
from eke_ops.modules.chatbot.dto import AskRequest, AskResponse, Citation
from eke_ops.modules.identity.audit import record_decision
from eke_ops.modules.identity.dto import DocumentScope
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal, check_authorization
from eke_ops.modules.retrieval.adapters.postgres import PostgresKeywordRetriever

_graph = build_rag_graph(PostgresKeywordRetriever())


def ask(principal: Principal, request: AskRequest) -> AskResponse:
    scope = DocumentScope(principal.organization_id, principal.organization_id)
    allowed, reason = check_authorization(principal, "document:read", scope)
    if not allowed:
        record_decision(principal, "document:read", "search", None, False, reason)
        raise AuthorizationDenied(reason)
    result = _graph.invoke({"principal": principal, "question": request.question, "top_k": request.top_k})
    citations = [Citation(**doc.metadata) for doc in result["documents"]]
    record_decision(principal, "document:read", "search", None, True, "filtered")
    return AskResponse(answer=result["answer"], citations=citations, answer_mode="extractive")

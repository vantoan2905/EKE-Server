"""Translate LangGraph output to the HTTP-independent chat contract."""

from eke_ops.modules.agents.rag import build_rag_graph
from eke_ops.modules.chatbot.dto import AskRequest, AskResponse, Citation
from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.retrieval.ports import Retriever


class ExtractiveAnswer:
    def __init__(self, retriever: Retriever) -> None:
        self.graph = build_rag_graph(retriever)

    def __call__(self, principal: Principal, request: AskRequest) -> AskResponse:
        result = self.graph.invoke(
            {"principal": principal, "question": request.question, "top_k": request.top_k}
        )
        return AskResponse(
            answer=result["answer"],
            citations=[Citation(**document.metadata) for document in result["documents"]],
            answer_mode="extractive",
        )

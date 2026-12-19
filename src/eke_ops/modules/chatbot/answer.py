"""Translate LangGraph output to the HTTP-independent chat contract."""

import re

from langchain_core.runnables import Runnable

from eke_ops.modules.agents.rag import ABSTAIN, build_rag_graph
from eke_ops.modules.chatbot.dto import AskRequest, AskResponse, Citation
from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.retrieval.ports import Retriever


class ExtractiveAnswer:
    def __init__(self, retriever: Retriever, generator: Runnable | None = None) -> None:
        self.graph = build_rag_graph(retriever)
        self.generated = build_rag_graph(retriever, generator) if generator is not None else None

    def __call__(self, principal: Principal, request: AskRequest) -> AskResponse:
        graph = self.generated if request.mode == "slm" else self.graph
        if graph is None:
            raise RuntimeError("SLM generation unavailable")
        result = graph.invoke(
            {
                "principal": principal,
                "question": request.question,
                "top_k": request.top_k,
                "document_id": request.document_id,
                "version_id": request.version_id,
            }
        )
        citations = [Citation(**document.metadata) for document in result["documents"]]
        answer = result["answer"]
        if request.mode == "slm":
            identifiers = set(re.findall(r"\[([^\[\]]+)\]", answer))
            for index, citation in enumerate(citations, start=1):
                citation.reference = f"S{index}"
            known = {citation.reference for citation in citations}
            if not identifiers or not identifiers <= known:
                answer, citations = ABSTAIN, []
            else:
                citations = [
                    citation for citation in citations if citation.reference in identifiers
                ]
        return AskResponse(
            answer=answer,
            citations=citations,
            answer_mode=request.mode,
        )

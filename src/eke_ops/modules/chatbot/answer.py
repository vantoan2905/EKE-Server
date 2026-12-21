"""Translate LangGraph output to the HTTP-independent chat contract."""

import re

from langchain_core.runnables import Runnable

from eke_ops.modules.agents.rag import ABSTAIN, build_rag_graph
from eke_ops.modules.chatbot.dto import AskRequest, AskResponse, Citation
from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.retrieval.ports import Retriever

from .answer_model_unavailable import AnswerModelUnavailable


class ExtractiveAnswer:
    def __init__(
        self,
        retriever: Retriever,
        generator: Runnable | None = None,
        *,
        openai_generator: Runnable | None = None,
        default_mode: str = "extractive",
    ) -> None:
        self.graph = build_rag_graph(retriever)
        self.generated = {
            mode: build_rag_graph(retriever, model)
            for mode, model in (("slm", generator), ("openai", openai_generator))
            if model is not None
        }
        self.default_mode = default_mode

    def __call__(self, principal: Principal, request: AskRequest) -> AskResponse:
        mode = request.mode or self.default_mode
        graph = self.graph if mode == "extractive" else self.generated.get(mode)
        if graph is None:
            detail = (
                "OpenAI API is not configured" if mode == "openai" else "Local SLM is not configured"
            )
            raise AnswerModelUnavailable(detail)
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
        if mode != "extractive":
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
            answer_mode=mode,
        )

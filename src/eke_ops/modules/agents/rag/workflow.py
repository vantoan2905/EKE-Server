"""LangGraph RAG flow over authorized evidence."""

from typing import Literal

from langchain_core.documents import Document
from langchain_core.runnables import Runnable, RunnableLambda
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from eke_ops.modules.retrieval.ports import Retriever, SearchRequest

from .generation import extractive_answer
from .state import RAGState

ABSTAIN = "I don't have enough authorized evidence to answer that question."


class RAGWorkflow:
    """Retrieve authorized evidence and generate a cited answer or abstain."""

    def __init__(self, retriever: Retriever, generator: Runnable | None = None) -> None:
        self.retriever = retriever
        self.answerer = generator if generator is not None else RunnableLambda(extractive_answer)

    def retrieve(self, state: RAGState) -> dict:
        hits = self.retriever.search(
            SearchRequest(
                state["principal"],
                state["question"],
                state.get("top_k", 5),
                state.get("document_id"),
                state.get("version_id"),
            )
        )
        documents = [
            Document(
                page_content=hit.text,
                metadata={
                    "chunk_id": hit.chunk_id,
                    "document_id": hit.document_id,
                    "title": hit.title,
                    "version": hit.version,
                    "score": hit.score,
                    "version_id": hit.version_id,
                    "quote": hit.text,
                    "source_locations": hit.source_locations,
                },
            )
            for hit in hits
        ]
        return {"documents": documents}

    @staticmethod
    def route(state: RAGState) -> Literal["answer", "abstain"]:
        return "answer" if state["documents"] else "abstain"

    def answer(self, state: RAGState) -> dict:
        output = self.answerer.invoke(
            {"question": state["question"], "documents": state["documents"]}
        )
        if not isinstance(output, str) or not output.strip():
            raise ValueError("answer generator must return a nonempty string")
        return {"answer": output}

    @staticmethod
    def abstain(state: RAGState) -> dict:
        return {"answer": ABSTAIN}

    def compile(self) -> CompiledStateGraph:
        graph = StateGraph(RAGState)
        graph.add_node("retrieve", self.retrieve)
        graph.add_node("answer", self.answer)
        graph.add_node("abstain", self.abstain)
        graph.add_edge(START, "retrieve")
        graph.add_conditional_edges("retrieve", self.route)
        graph.add_edge("answer", END)
        graph.add_edge("abstain", END)
        return graph.compile()


def build_rag_graph(retriever: Retriever, generator: Runnable | None = None) -> CompiledStateGraph:
    return RAGWorkflow(retriever, generator).compile()

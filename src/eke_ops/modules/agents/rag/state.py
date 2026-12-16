from typing import TypedDict

from langchain_core.documents import Document

from eke_ops.modules.identity.policy import Principal


class RAGState(TypedDict, total=False):
    question: str
    principal: Principal
    top_k: int
    documents: list[Document]
    answer: str

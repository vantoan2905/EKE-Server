"""Provider-independent retrieval contracts."""
from dataclasses import dataclass
from typing import Protocol

from eke_ops.modules.identity.policy import Principal


@dataclass(frozen=True)
class SearchRequest:
    principal: Principal
    query: str
    top_k: int = 5


@dataclass(frozen=True)
class SearchHit:
    chunk_id: str
    document_id: str
    title: str
    version: int
    text: str
    score: float


class Retriever(Protocol):
    def search(self, request: SearchRequest) -> list[SearchHit]:
        """Return only text the trusted principal is allowed to read."""
        ...

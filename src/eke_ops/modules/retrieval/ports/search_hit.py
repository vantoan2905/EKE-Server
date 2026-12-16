from dataclasses import dataclass


@dataclass(frozen=True)
class SearchHit:
    chunk_id: str
    document_id: str
    title: str
    version: int
    text: str
    score: float

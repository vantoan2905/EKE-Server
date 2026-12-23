from dataclasses import asdict
from typing import Any

from pydantic import BaseModel

from eke_ops.modules.retrieval.ports import SearchHit


class SearchHitResponse(BaseModel):
    chunk_id: str
    document_id: str
    version_id: str | None
    title: str
    version: int
    text: str
    score: float
    source_locations: list[dict[str, Any]]
    metadata: dict[str, Any]

    @classmethod
    def of(cls, hit: SearchHit) -> "SearchHitResponse":
        return cls(**asdict(hit))

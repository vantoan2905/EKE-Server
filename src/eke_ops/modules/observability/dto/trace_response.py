from dataclasses import asdict
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from ..trace_record import TraceRecord


class TraceResponse(BaseModel):
    id: str
    user_id: str
    kind: str
    status: str
    latency_ms: int
    question: str
    retriever: str | None
    answer_mode: str | None
    terminated: str | None
    error: str | None
    input_tokens: int
    output_tokens: int
    chunk_ids: list[str]
    cited_chunk_ids: list[str]
    steps: list[dict[str, Any]]
    created_at: datetime | None

    @classmethod
    def of(cls, record: TraceRecord) -> "TraceResponse":
        values = asdict(record)
        values.pop("organization_id")
        return cls(**values)

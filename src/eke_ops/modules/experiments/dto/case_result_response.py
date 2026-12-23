from dataclasses import asdict
from typing import Any

from pydantic import BaseModel

from ..case_result_record import CaseResultRecord


class CaseResultResponse(BaseModel):
    case_id: str
    retrieved_chunk_ids: list[str]
    answer_citation_chunk_ids: list[str]
    latency_ms: int
    input_tokens: int
    output_tokens: int
    metrics: dict[str, Any]
    access_violation_chunk_ids: list[str]
    abstained: bool
    error: str | None

    @classmethod
    def of(cls, record: CaseResultRecord) -> "CaseResultResponse":
        return cls(**asdict(record))

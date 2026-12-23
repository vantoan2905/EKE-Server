from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class TraceRecord:
    """One search, chat or agent request: identifiers and measurements, no document text."""

    id: str
    organization_id: str
    user_id: str
    kind: str
    status: str
    latency_ms: int
    question: str = ""
    retriever: str | None = None
    answer_mode: str | None = None
    terminated: str | None = None
    error: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    chunk_ids: tuple[str, ...] = ()
    cited_chunk_ids: tuple[str, ...] = ()
    steps: tuple[dict, ...] = ()
    created_at: datetime | None = None

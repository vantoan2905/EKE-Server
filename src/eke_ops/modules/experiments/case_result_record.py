from dataclasses import dataclass, field


@dataclass(frozen=True)
class CaseResultRecord:
    case_id: str
    retrieved_chunk_ids: tuple[str, ...] = ()
    answer_citation_chunk_ids: tuple[str, ...] = ()
    latency_ms: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    metrics: dict = field(default_factory=dict)
    access_violation_chunk_ids: tuple[str, ...] = ()
    abstained: bool = False
    error: str | None = None

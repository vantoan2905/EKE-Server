from dataclasses import dataclass, field


@dataclass
class Span:
    """Details a service attaches to the trace of the request it is handling."""

    retriever: str | None = None
    answer_mode: str | None = None
    terminated: str | None = None
    chunk_ids: list[str] = field(default_factory=list)
    cited_chunk_ids: list[str] = field(default_factory=list)
    steps: list[dict] = field(default_factory=list)

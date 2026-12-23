from dataclasses import dataclass, field


@dataclass(frozen=True)
class SearchHit:
    chunk_id: str
    document_id: str
    title: str
    version: int
    text: str
    score: float
    version_id: str | None = None
    source_locations: list[dict] = field(default_factory=list)
    # Retriever name and version plus ranking details, such as fused ranks.
    metadata: dict = field(default_factory=dict)

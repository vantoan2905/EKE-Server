from dataclasses import dataclass, field


@dataclass(frozen=True)
class IndexedChunk:
    """A chunk vector with the access metadata used to filter index candidates."""

    chunk_id: str
    document_id: str
    version_id: str | None
    vector: list[float]
    access: dict = field(default_factory=dict)

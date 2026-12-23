"""In-process vector index for tests and small demos."""

import math
from collections.abc import Sequence

from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.retrieval.ports import IndexedChunk


class MemoryVectorIndex:
    """Filters by tenant only; callers must recheck access as with any index."""

    def __init__(self) -> None:
        self.chunks: dict[str, IndexedChunk] = {}

    def replace_document(self, document_id: str, chunks: Sequence[IndexedChunk]) -> None:
        self.delete_document(document_id)
        self.chunks.update((chunk.chunk_id, chunk) for chunk in chunks)

    def delete_document(self, document_id: str) -> None:
        for chunk_id in [k for k, v in self.chunks.items() if v.document_id == document_id]:
            del self.chunks[chunk_id]

    def reset(self) -> None:
        self.chunks.clear()

    def search(
        self, vector: list[float], principal: Principal, limit: int
    ) -> list[tuple[str, float]]:
        def cosine(other: list[float]) -> float:
            dot = sum(a * b for a, b in zip(vector, other, strict=True))
            norm = math.sqrt(sum(a * a for a in vector)) * math.sqrt(sum(b * b for b in other))
            return dot / norm if norm else 0.0

        scored = [
            (chunk.chunk_id, cosine(chunk.vector))
            for chunk in self.chunks.values()
            if chunk.access.get("organization_id") == principal.organization_id
        ]
        return sorted(scored, key=lambda item: (-item[1], item[0]))[:limit]

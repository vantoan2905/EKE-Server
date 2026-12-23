from collections.abc import Sequence
from typing import Protocol

from eke_ops.modules.identity.policy import Principal

from .indexed_chunk import IndexedChunk


class VectorIndex(Protocol):
    """A rebuildable projection of current chunk versions.

    Filters narrow candidates only; PostgreSQL stays the authorization source.
    """

    def replace_document(self, document_id: str, chunks: Sequence[IndexedChunk]) -> None: ...

    def delete_document(self, document_id: str) -> None: ...

    def reset(self) -> None: ...

    def search(
        self, vector: list[float], principal: Principal, limit: int
    ) -> list[tuple[str, float]]: ...

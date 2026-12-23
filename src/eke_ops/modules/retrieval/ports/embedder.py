from collections.abc import Sequence
from typing import Protocol


class Embedder(Protocol):
    """Turn text into fixed-size vectors; `name` identifies model and version."""

    name: str
    dimension: int

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...

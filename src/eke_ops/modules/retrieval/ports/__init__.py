"""Provider-independent retrieval contracts."""

from .embedder import Embedder
from .indexed_chunk import IndexedChunk
from .retriever import Retriever
from .search_hit import SearchHit
from .search_request import SearchRequest
from .vector_index import VectorIndex

__all__ = [
    "Embedder",
    "IndexedChunk",
    "Retriever",
    "SearchHit",
    "SearchRequest",
    "VectorIndex",
]

"""Provider-independent retrieval contracts."""

from .retriever import Retriever
from .search_hit import SearchHit
from .search_request import SearchRequest

__all__ = ["SearchRequest", "SearchHit", "Retriever"]

from typing import Protocol

from .search_hit import SearchHit
from .search_request import SearchRequest


class Retriever(Protocol):
    def search(self, request: SearchRequest) -> list[SearchHit]:
        """Return only text the trusted principal is allowed to read."""
        ...

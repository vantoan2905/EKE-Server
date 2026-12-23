from pydantic import BaseModel

from .search_hit_response import SearchHitResponse


class SearchResponse(BaseModel):
    retriever: str
    hits: list[SearchHitResponse]

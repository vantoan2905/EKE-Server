from eke_ops.modules.retrieval.ports import Retriever, SearchHit, SearchRequest


class RecordingRetriever:
    """Collect every hit of a case, in order, so retrieval and answers can be scored."""

    def __init__(self, retriever: Retriever) -> None:
        self.retriever = retriever
        self.hits: list[SearchHit] = []

    def reset(self) -> None:
        self.hits = []

    def search(self, request: SearchRequest) -> list[SearchHit]:
        hits = self.retriever.search(request)
        seen = {hit.chunk_id for hit in self.hits}
        self.hits.extend(hit for hit in hits if hit.chunk_id not in seen)
        return hits

    def record(self, hits: list[SearchHit]) -> list[SearchHit]:
        """Add evidence obtained without a search, such as a document read by an agent."""
        seen = {hit.chunk_id for hit in self.hits}
        self.hits.extend(hit for hit in hits if hit.chunk_id not in seen)
        return hits

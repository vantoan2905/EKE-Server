from eke_ops.modules.retrieval.ports import Retriever, SearchHit, SearchRequest


class RecordingRetriever:
    """Keep the hits of the last search so a run can score retrieval and answer together."""

    def __init__(self, retriever: Retriever) -> None:
        self.retriever = retriever
        self.hits: list[SearchHit] = []

    def search(self, request: SearchRequest) -> list[SearchHit]:
        self.hits = self.retriever.search(request)
        return self.hits

"""Hybrid retrieval with reciprocal rank fusion of keyword and dense results."""

from dataclasses import replace

from eke_ops.modules.retrieval.ports import Retriever, SearchHit, SearchRequest

HYBRID_RETRIEVER = "hybrid-rrf-1"


def reciprocal_rank_fusion(
    rankings: dict[str, list[SearchHit]], top_k: int, k: int = 60
) -> list[SearchHit]:
    """Score each chunk by the sum of 1 / (k + rank) over the rankings it appears in."""
    scores: dict[str, float] = {}
    details: dict[str, dict] = {}
    hits: dict[str, SearchHit] = {}
    for name, ranking in rankings.items():
        for rank, hit in enumerate(ranking, start=1):
            scores[hit.chunk_id] = scores.get(hit.chunk_id, 0.0) + 1 / (k + rank)
            details.setdefault(hit.chunk_id, {})[f"{name}_rank"] = rank
            details[hit.chunk_id][f"{name}_score"] = hit.score
            hits.setdefault(hit.chunk_id, hit)
    ordered = sorted(scores, key=lambda chunk_id: (-scores[chunk_id], chunk_id))[:top_k]
    return [
        replace(
            hits[chunk_id],
            score=round(scores[chunk_id], 6),
            metadata={"retriever": HYBRID_RETRIEVER, "rrf_k": k, **details[chunk_id]},
        )
        for chunk_id in ordered
    ]


class HybridRetriever:
    """Both inputs enforce authorization, so the fused list holds only readable chunks."""

    name = "hybrid"

    def __init__(self, keyword: Retriever, dense: Retriever, k: int = 60) -> None:
        self.keyword = keyword
        self.dense = dense
        self.k = k

    def with_min_score(self, min_score: float) -> "HybridRetriever":
        return HybridRetriever(self.keyword, self.dense.with_min_score(min_score), self.k)

    def search(self, request: SearchRequest) -> list[SearchHit]:
        if request.document_id:
            return self.keyword.search(request)
        candidates = replace(request, top_k=min(20, max(request.top_k * 3, 10)))
        return reciprocal_rank_fusion(
            {
                "keyword": self.keyword.search(candidates),
                "dense": self.dense.search(candidates),
            },
            request.top_k,
            self.k,
        )

"""Dense retrieval: vector candidates, then a PostgreSQL authorization recheck."""

import logging
from collections.abc import Callable
from dataclasses import replace

from eke_ops.modules.identity.dto import DocumentScope
from eke_ops.modules.identity.policy import check_authorization
from eke_ops.modules.retrieval.ports import (
    Embedder,
    Retriever,
    SearchHit,
    SearchRequest,
    VectorIndex,
)
from eke_ops.modules.retrieval.text import has_words

DENSE_RETRIEVER = "dense-1"
logger = logging.getLogger(__name__)

LoadAuthorized = Callable[[SearchRequest, list[str]], dict[str, SearchHit]]


class DenseRetriever:
    """Return the nearest chunks the principal may read now.

    The index filter narrows candidates by tenant and access metadata. Every
    candidate is then reloaded from PostgreSQL under the same policy as keyword
    search, so a stale or poisoned index entry is dropped rather than returned.
    The index holds current versions only; document- or version-scoped requests
    use the fallback retriever.
    """

    name = "dense"

    def __init__(
        self,
        embedder: Embedder,
        index: VectorIndex,
        load_authorized: LoadAuthorized,
        fallback: Retriever,
        oversample: int = 4,
        min_score: float = 0.0,
    ) -> None:
        self.embedder = embedder
        self.index = index
        self.load_authorized = load_authorized
        self.fallback = fallback
        self.oversample = oversample
        # Nearest neighbours always exist; a floor lets dense search abstain.
        self.min_score = min_score

    def with_min_score(self, min_score: float) -> "DenseRetriever":
        return DenseRetriever(
            self.embedder,
            self.index,
            self.load_authorized,
            self.fallback,
            self.oversample,
            min_score,
        )

    def search(self, request: SearchRequest) -> list[SearchHit]:
        if not has_words(request.query) or not 1 <= request.top_k <= 20:
            raise ValueError("query must be nonempty and top_k must be between 1 and 20")
        if request.document_id:
            return self.fallback.search(request)
        scope = DocumentScope(request.principal.organization_id, request.principal.organization_id)
        if not check_authorization(request.principal, "document:read", scope)[0]:
            return []
        vector = self.embedder.embed_query(request.query)
        candidates = [
            (chunk_id, score)
            for chunk_id, score in self.index.search(
                vector, request.principal, min(request.top_k * self.oversample, 100)
            )
            if score >= self.min_score
        ]
        authorized = self.load_authorized(request, [chunk_id for chunk_id, _ in candidates])
        dropped = sum(chunk_id not in authorized for chunk_id, _ in candidates)
        if dropped:
            logger.info("Dense recheck dropped %d unauthorized or stale candidates", dropped)
        hits = []
        for chunk_id, score in candidates:
            hit = authorized.get(chunk_id)
            if hit is None:
                continue
            hits.append(
                replace(
                    hit,
                    score=score,
                    metadata={
                        "retriever": DENSE_RETRIEVER,
                        "embedding_model": self.embedder.name,
                        "dense_score": score,
                        "min_score": self.min_score,
                    },
                )
            )
            if len(hits) == request.top_k:
                break
        return hits

import math
from unittest.mock import Mock

import pytest

from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.retrieval.adapters.dense import DenseRetriever
from eke_ops.modules.retrieval.adapters.hybrid import HybridRetriever, reciprocal_rank_fusion
from eke_ops.modules.retrieval.adapters.memory_index import MemoryVectorIndex
from eke_ops.modules.retrieval.adapters.qdrant_filter import access_filter
from eke_ops.modules.retrieval.embedders import HashingEmbedder, create_embedder
from eke_ops.modules.retrieval.ports import IndexedChunk, SearchHit, SearchRequest

ENG = Principal("eng", "org", "Employee", frozenset({"engineering"}), frozenset({"atlas"}))
TEXTS = {
    "release": "The Atlas pilot release is scheduled for 15 March 2027.",
    "budget": "The approved Atlas pilot budget is USD 120,000.",
    "other-tenant": "The Atlas pilot release moved to April.",
}


def hit(chunk_id, score=0.0):
    return SearchHit(chunk_id, f"doc-{chunk_id}", chunk_id, 1, TEXTS.get(chunk_id, ""), score)


def dense(readable=("release",), min_score=0.0):
    embedder = HashingEmbedder()
    index = MemoryVectorIndex()
    for chunk_id, text in TEXTS.items():
        org = "other" if chunk_id == "other-tenant" else "org"
        index.replace_document(
            f"doc-{chunk_id}",
            [
                IndexedChunk(
                    chunk_id,
                    f"doc-{chunk_id}",
                    "v1",
                    embedder.embed_query(text),
                    {"organization_id": org},
                )
            ],
        )
    load = Mock(side_effect=lambda request, ids: {i: hit(i) for i in ids if i in readable})
    fallback = Mock()
    return DenseRetriever(embedder, index, load, fallback, min_score=min_score), load, fallback


def test_hashing_embedder_is_deterministic_and_normalized():
    embedder = HashingEmbedder(64)
    first, again = embedder.embed_query("Atlas release"), embedder.embed_query("Atlas release")
    assert first == again and len(first) == 64
    assert math.isclose(sum(value * value for value in first), 1.0)
    similar = sum(a * b for a, b in zip(first, embedder.embed_query("Atlas releases"), strict=True))
    unrelated = sum(a * b for a, b in zip(first, embedder.embed_query("help desk"), strict=True))
    assert similar > unrelated


def test_embedder_factory_rejects_unknown_providers():
    assert create_embedder("hashing", "32").dimension == 32
    with pytest.raises(ValueError):
        create_embedder("unknown")
    with pytest.raises(ValueError):
        create_embedder("openai", api_key="")


def test_dense_search_returns_only_rechecked_chunks():
    retriever, load, _ = dense()
    hits = retriever.search(SearchRequest(ENG, "Atlas pilot budget", 3))
    # The index offered the budget chunk, but PostgreSQL rejected it.
    assert "budget" in load.call_args.args[1]
    assert "other-tenant" not in load.call_args.args[1]
    assert [item.chunk_id for item in hits] == ["release"]
    assert hits[0].metadata["retriever"] == "dense-1"
    assert hits[0].metadata["embedding_model"] == "hashing-v1-512"
    assert hits[0].score > 0


def test_dense_floor_lets_irrelevant_questions_abstain():
    retriever, *_ = dense(min_score=0.99)
    assert retriever.search(SearchRequest(ENG, "help desk hours", 3)) == []
    assert retriever.with_min_score(0.0).search(SearchRequest(ENG, "Atlas release", 3))


def test_dense_uses_fallback_for_document_scoped_requests_and_denies_unknown_roles():
    retriever, load, fallback = dense()
    fallback.search.return_value = [hit("release")]
    request = SearchRequest(ENG, "Atlas", 3, "doc-release", "v1")
    assert retriever.search(request) == [hit("release")]
    fallback.search.assert_called_once_with(request)
    stranger = Principal("x", "org", "Unknown", frozenset(), frozenset())
    assert retriever.search(SearchRequest(stranger, "Atlas", 3)) == []
    load.assert_not_called()


def test_reciprocal_rank_fusion_rewards_agreement():
    fused = reciprocal_rank_fusion(
        {"keyword": [hit("a", 2.0), hit("b", 1.0)], "dense": [hit("b", 0.9), hit("c", 0.8)]}, 3
    )
    assert [item.chunk_id for item in fused] == ["b", "a", "c"]
    assert fused[0].metadata == {
        "retriever": "hybrid-rrf-1",
        "rrf_k": 60,
        "keyword_rank": 2,
        "keyword_score": 1.0,
        "dense_rank": 1,
        "dense_score": 0.9,
    }
    assert fused[0].score == round(1 / 62 + 1 / 61, 6)


def test_hybrid_requests_extra_candidates_and_keeps_document_scope_on_keyword():
    keyword, dense_retriever = Mock(), Mock()
    keyword.search.return_value = [hit("a")]
    dense_retriever.search.return_value = [hit("b")]
    hybrid = HybridRetriever(keyword, dense_retriever)
    assert [item.chunk_id for item in hybrid.search(SearchRequest(ENG, "q", 1))] == ["a"]
    assert keyword.search.call_args.args[0].top_k == 10
    scoped = SearchRequest(ENG, "q", 2, "doc", "v1")
    hybrid.search(scoped)
    keyword.search.assert_called_with(scoped)
    assert dense_retriever.search.call_count == 1


def test_qdrant_filter_mirrors_the_read_policy():
    rules = access_filter(ENG)["must"]
    assert {"key": "organization_id", "match": {"value": "org"}} in rules
    assert {"key": "archived", "match": {"value": False}} in rules
    assert {
        "should": [
            {"is_empty": {"key": "departments"}},
            {"key": "departments", "match": {"any": ["engineering"]}},
        ]
    } in rules
    nobody = Principal("n", "org", "Employee", frozenset(), frozenset())
    assert {"should": [{"is_empty": {"key": "projects"}}]} in access_filter(nobody)["must"]

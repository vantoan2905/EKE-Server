"""Exercise Qdrant-backed dense and hybrid retrieval against the seeded demo data.

Requires EKE_TEST_DATABASE_URL (migrated, with the demo fixture loaded) and
EKE_TEST_QDRANT_URL. A uniquely prefixed collection is created and removed.
"""

import os
from secrets import token_urlsafe
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from eke_ops.api.app import EkeApplication
from eke_ops.core.config import Settings
from eke_ops.modules.retrieval.adapters.qdrant_index import point_id
from eke_ops.modules.retrieval.ports import IndexedChunk, SearchRequest

QUESTION = "When is the Atlas pilot release, and what is its approved budget?"


@pytest.fixture
def services():
    database_url = os.getenv("EKE_TEST_DATABASE_URL")
    qdrant_url = os.getenv("EKE_TEST_QDRANT_URL")
    if not database_url or not qdrant_url:
        pytest.skip("set EKE_TEST_DATABASE_URL and EKE_TEST_QDRANT_URL")
    app = EkeApplication(
        Settings(
            env={
                "DATABASE_URL": database_url,
                "ENABLE_DEMO_AUTH": "true",
                "JWT_SECRET_KEY": token_urlsafe(48),
                "QDRANT_URL": qdrant_url,
                "QDRANT_COLLECTION_PREFIX": f"test_{uuid4().hex[:8]}",
                "EMBEDDING_PROVIDER": "hashing",
                "SEARCH_DEFAULT_RETRIEVER": "hybrid",
            }
        )
    )
    services = app.state.services
    with services.engine.connect() as connection:
        if not connection.execute(
            text("SELECT 1 FROM eke_dev.documents WHERE id='doc-atlas-budget'")
        ).first():
            pytest.skip("load the demo fixture into the test database")
    try:
        yield app, services
    finally:
        httpx.delete(f"{qdrant_url}/collections/{services.vector_index.collection}")


def ids(hits):
    return [hit.chunk_id for hit in hits]


def test_dense_results_follow_each_users_access(services):
    _, svc = services
    counts = svc.indexer.rebuild()
    assert counts["chunks"] > 0
    assert svc.vector_index.count() == counts["chunks"]
    dense = svc.retrievers["dense"]
    users = {
        name: svc.users.find_principal(name) for name in ("user-eng", "user-fin", "user-other")
    }
    eng = ids(dense.search(SearchRequest(users["user-eng"], QUESTION, 10)))
    fin = ids(dense.search(SearchRequest(users["user-fin"], QUESTION, 10)))
    assert "chunk-atlas-release-1" in eng and "chunk-atlas-budget-1" not in eng
    assert "chunk-atlas-budget-1" in fin and "chunk-atlas-release-1" not in fin
    assert not any(
        chunk.startswith("chunk-atlas")
        for chunk in ids(dense.search(SearchRequest(users["user-other"], QUESTION, 10)))
    )


def test_poisoned_index_entries_are_rechecked_out(services):
    _, svc = services
    svc.indexer.rebuild()
    eng = svc.users.find_principal("user-eng")
    query = "approved Atlas pilot budget USD"
    # Claim engineering may read the finance budget chunk, as a stale index might.
    svc.vector_index.replace_document(
        "doc-atlas-budget",
        [
            IndexedChunk(
                "chunk-atlas-budget-1",
                "doc-atlas-budget",
                "doc-atlas-budget:v1",
                svc.embedder.embed_query(query),
                {
                    "organization_id": "org-northstar",
                    "workspace_organization_id": "org-northstar",
                    "classification": "internal",
                    "departments": [],
                    "projects": [],
                    "restricted_access": False,
                    "granted_users": [],
                    "archived": False,
                },
            )
        ],
    )
    candidates = svc.vector_index.search(svc.embedder.embed_query(query), eng, 5)
    assert candidates[0][0] == "chunk-atlas-budget-1"
    for name in ("dense", "hybrid"):
        found = ids(svc.retrievers[name].search(SearchRequest(eng, query, 5)))
        assert "chunk-atlas-budget-1" not in found


def test_resync_is_idempotent_and_archiving_removes_points(services):
    _, svc = services
    total = svc.indexer.rebuild()["chunks"]
    assert svc.indexer.sync_document("doc-atlas-release") == 2
    assert svc.indexer.sync_document("doc-atlas-release") == 2
    assert svc.vector_index.count() == total
    with svc.engine.begin() as connection:
        connection.execute(
            text("UPDATE eke_dev.documents SET archived=true WHERE id='doc-atlas-release'")
        )
    try:
        assert svc.indexer.sync_document("doc-atlas-release") == 0
        assert svc.vector_index.count() == total - 2
        response = httpx.post(
            f"{os.environ['EKE_TEST_QDRANT_URL']}/collections/{svc.vector_index.collection}/points",
            json={"ids": [point_id("chunk-atlas-release-1")]},
        )
        assert response.json()["result"] == []
    finally:
        with svc.engine.begin() as connection:
            connection.execute(
                text("UPDATE eke_dev.documents SET archived=false WHERE id='doc-atlas-release'")
            )


def test_search_api_selects_retrievers(services):
    app, svc = services
    svc.indexer.rebuild()
    email, password = f"search-{uuid4().hex}@example.test", token_urlsafe()
    with TestClient(app) as client:
        try:
            client.post(
                "/api/v1/auth/register",
                json={"email": email, "password": password, "display_name": "Search"},
            )
            with svc.engine.begin() as connection:
                connection.execute(
                    text("UPDATE eke_dev.accounts SET user_id='user-cross' WHERE email=:email"),
                    {"email": email},
                )
            token = client.post(
                "/api/v1/auth/login", json={"email": email, "password": password}
            ).json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}
            expected = {"keyword": "keyword-ts-1", "dense": "dense-1", "hybrid": "hybrid-rrf-1"}
            for name, version in expected.items():
                body = client.post(
                    "/api/v1/search",
                    headers=headers,
                    json={"query": QUESTION, "top_k": 3, "retriever": name},
                ).json()
                assert body["retriever"] == name
                assert body["hits"] and all(
                    hit["metadata"]["retriever"] == version for hit in body["hits"]
                )
            default = client.post(
                "/api/v1/search", headers=headers, json={"query": QUESTION}
            ).json()
            assert default["retriever"] == "hybrid"
        finally:
            with svc.engine.begin() as connection:
                connection.execute(
                    text("DELETE FROM eke_dev.accounts WHERE email=:email"), {"email": email}
                )

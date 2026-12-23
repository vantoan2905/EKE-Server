from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from eke_ops.api.app import EkeApplication
from eke_ops.api.dependencies import get_identity_service
from eke_ops.core.config import Settings
from eke_ops.modules.identity.dto import AuthenticatedAccount
from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.retrieval.ports import SearchHit
from eke_ops.modules.users.service import IdentityService

READER = Principal("reader", "org", "Employee", frozenset(), frozenset())


@pytest.fixture
def api():
    app = EkeApplication(Settings(env={"DATABASE_URL": "sqlite://"}))
    account = AuthenticatedAccount("account", "user@example.test", "User", "user")
    services = app.state.services
    services.guard.verify = Mock(return_value=(account, "token-hash"))
    identity = Mock(spec=IdentityService)
    identity.resolve_principal.return_value = READER
    app.dependency_overrides[get_identity_service] = lambda: identity
    audit = Mock()
    services.audit.record_decision = audit
    keyword = Mock()
    services.__dict__["retrievers"] = {"keyword": keyword}
    with TestClient(app, headers={"Authorization": "Bearer test-token"}) as client:
        yield client, identity, keyword, audit


def test_search_returns_hits_with_retriever_metadata(api):
    client, _, keyword, audit = api
    keyword.search.return_value = [
        SearchHit("c1", "d1", "Title", 2, "Text", 0.5, "v1", metadata={"retriever": "keyword-ts-1"})
    ]
    response = client.post("/api/v1/search", json={"query": "Atlas", "top_k": 2})
    assert response.status_code == 200
    body = response.json()
    assert body["retriever"] == "keyword"
    assert body["hits"][0]["metadata"] == {"retriever": "keyword-ts-1"}
    request = keyword.search.call_args.args[0]
    assert (request.principal, request.query, request.top_k) == (READER, "Atlas", 2)
    audit.assert_called_once_with(READER, "document:read", "search", None, True, "filtered:keyword")


def test_unconfigured_retriever_is_unavailable(api):
    client, *_ = api
    response = client.post("/api/v1/search", json={"query": "Atlas", "retriever": "dense"})
    assert response.status_code == 503


def test_search_is_denied_before_retrieval_for_unknown_roles(api):
    client, identity, keyword, audit = api
    denied = Principal("x", "org", "Unknown", frozenset(), frozenset())
    identity.resolve_principal.return_value = denied
    assert client.post("/search", json={"query": "Atlas"}).status_code == 403
    keyword.search.assert_not_called()
    audit.assert_called_once_with(denied, "document:read", "search", None, False, "role_denied")


def test_dense_default_requires_a_vector_index():
    with pytest.raises(ValueError, match="QDRANT_URL"):
        Settings(env={"DATABASE_URL": "sqlite://", "SEARCH_DEFAULT_RETRIEVER": "hybrid"})

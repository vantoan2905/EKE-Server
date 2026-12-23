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
    services.audit.record_decision = Mock()
    keyword = Mock()
    keyword.search.return_value = [
        SearchHit("c1", "d1", "Plan", 1, "The release is on 15 March 2027.", 0.5, "v1")
    ]
    services.__dict__["retrievers"] = {"keyword": keyword}
    services.chat.verify = Mock(return_value=True)
    with TestClient(app, headers={"Authorization": "Bearer test-token"}) as client:
        yield client, identity, services


def test_agent_answers_with_steps_and_audits(api):
    client, _, services = api
    response = client.post("/api/v1/agent/ask", json={"question": "When is the release?"})
    assert response.status_code == 200
    body = response.json()
    assert body["terminated"] == "answered"
    assert body["answer_mode"] == "agent:heuristic-2"
    assert [c["chunk_id"] for c in body["citations"]] == ["c1"]
    assert [step["action"] for step in body["steps"]] == ["search", "finish"]
    assert "text" not in body["steps"][0]
    services.audit.record_decision.assert_called_with(
        READER, "document:read", "agent", None, True, "answered"
    )


def test_unconfigured_planners_and_retrievers_are_unavailable(api):
    client, *_ = api
    assert (
        client.post("/api/v1/agent/ask", json={"question": "Q", "planner": "openai"}).status_code
        == 503
    )
    assert (
        client.post("/api/v1/agent/ask", json={"question": "Q", "retriever": "dense"}).status_code
        == 503
    )


def test_agent_is_denied_for_unknown_roles(api):
    client, identity, services = api
    identity.resolve_principal.return_value = Principal(
        "x", "org", "Unknown", frozenset(), frozenset()
    )
    assert client.post("/agent/ask", json={"question": "Q"}).status_code == 403
    services.retrievers["keyword"].search.assert_not_called()

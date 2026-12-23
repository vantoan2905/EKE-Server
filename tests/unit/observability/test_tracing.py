from itertools import count
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage

from eke_ops.api.app import EkeApplication
from eke_ops.api.dependencies import get_identity_service, get_trace_service
from eke_ops.core.config import Settings
from eke_ops.modules.identity.dto import AuthenticatedAccount
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal
from eke_ops.modules.observability import Tracer, TraceRecord, TraceService
from eke_ops.modules.observability.trace_not_found import TraceNotFound
from eke_ops.modules.retrieval.ports import SearchRequest
from eke_ops.modules.retrieval.service import SearchService
from eke_ops.modules.users.service import IdentityService

READER = Principal("reader", "org", "Employee", frozenset(), frozenset())
ENGINEER = Principal("engineer", "org", "AI Engineer", frozenset(), frozenset())
STRANGER = Principal("stranger", "other", "AI Engineer", frozenset(), frozenset())


def tracer():
    saved: list[TraceRecord] = []
    ticks = count()
    return Tracer(saved.append, clock=lambda: next(ticks) / 100), saved


def test_tracer_records_outcome_latency_and_model_tokens():
    trace, saved = tracer()
    reply = AIMessage(
        content="ok",
        response_metadata={"model_name": "fake-model"},
        usage_metadata={"input_tokens": 12, "output_tokens": 3, "total_tokens": 15},
    )
    with trace(READER, "chat", "When?") as span:
        FakeMessagesListChatModel(responses=[reply]).invoke("When?")
        span.chunk_ids = ["c1", "c1", "c2"]
    with pytest.raises(AuthorizationDenied), trace(READER, "chat", "x"):
        raise AuthorizationDenied("role_denied")
    with pytest.raises(RuntimeError), trace(READER, "search", "y"):
        raise RuntimeError("index offline")

    ok, denied, failed = saved
    assert (ok.status, ok.latency_ms, ok.input_tokens, ok.output_tokens) == ("ok", 10, 12, 3)
    assert ok.chunk_ids == ("c1", "c2")
    assert (denied.status, denied.error) == ("denied", "role_denied")
    assert (failed.status, failed.error, failed.kind) == ("error", "RuntimeError", "search")


def test_a_failing_trace_store_never_breaks_the_request():
    trace = Tracer(Mock(side_effect=RuntimeError("db down")))
    with trace(READER, "search", "q") as span:
        span.retriever = "keyword"
    # Reaching here means the save error was swallowed.


def test_search_service_traces_denials_and_hits():
    trace, saved = tracer()
    retriever = Mock()
    retriever.search.return_value = []
    service = SearchService(lambda: {"keyword": retriever}, "keyword", Mock(), trace)
    service.search(READER, SearchRequest(READER, "budget", 3))
    outsider = Principal("o", "org", "Guest", frozenset(), frozenset())
    with pytest.raises(AuthorizationDenied):
        service.search(outsider, SearchRequest(outsider, "budget", 3))
    assert [(t.status, t.retriever) for t in saved] == [("ok", "keyword"), ("denied", None)]


TRACES = {
    "mine": TraceRecord("mine", "org", "engineer", "agent", "ok", 5, "My question"),
    "theirs": TraceRecord(
        "theirs",
        "org",
        "reader",
        "agent",
        "ok",
        7,
        "Their private question",
        chunk_ids=("public", "secret"),
        cited_chunk_ids=("secret",),
        steps=({"action": "search", "query": "salary bands", "refs": ["S1"]},),
    ),
    "foreign": TraceRecord("foreign", "other", "stranger", "chat", "ok", 1, "Q"),
}


def trace_service():
    store = Mock()
    store.get.side_effect = TRACES.get
    store.list.side_effect = lambda org, user, kind, limit: [
        t for t in TRACES.values() if t.organization_id == org and user in (None, t.user_id)
    ]
    audit = Mock()
    return TraceService(store, lambda principal: frozenset({"public"}), audit), audit


def test_colleagues_traces_are_redacted_for_trace_readers():
    service, audit = trace_service()
    theirs = service.get(ENGINEER, "theirs")
    assert theirs.question == "[redacted]"
    assert theirs.chunk_ids == ("public", "[redacted]")
    assert theirs.cited_chunk_ids == ("[redacted]",)
    assert theirs.steps[0]["query"] == "[redacted]" and theirs.steps[0]["refs"] == ["S1"]
    audit.assert_called_with(ENGINEER, "trace:read", "trace", "theirs", True, "organization")
    assert service.get(ENGINEER, "mine").question == "My question"
    listed = service.list(ENGINEER, organization=True)
    assert {t.id: t.question for t in listed} == {"mine": "My question", "theirs": "[redacted]"}


def test_trace_access_stays_within_the_user_and_organization():
    service, audit = trace_service()
    assert [t.id for t in service.list(READER)] == ["theirs"]
    with pytest.raises(AuthorizationDenied):
        service.list(READER, organization=True)
    audit.assert_called_with(READER, "trace:read", "trace", None, False, "role_denied")
    for principal, trace_id in ((READER, "mine"), (STRANGER, "theirs"), (ENGINEER, "foreign")):
        with pytest.raises(TraceNotFound):
            service.get(principal, trace_id)


@pytest.fixture
def api():
    app = EkeApplication(Settings(env={"DATABASE_URL": "sqlite://"}))
    account = AuthenticatedAccount("account", "user@example.test", "User", "user")
    app.state.services.guard.verify = Mock(return_value=(account, "token-hash"))
    identity = Mock(spec=IdentityService)
    identity.resolve_principal.return_value = READER
    service = Mock(spec=TraceService)
    app.dependency_overrides[get_identity_service] = lambda: identity
    app.dependency_overrides[get_trace_service] = lambda: service
    with TestClient(app, headers={"Authorization": "Bearer test-token"}) as client:
        yield client, service


def test_trace_api_lists_and_maps_errors(api):
    client, service = api
    service.list.return_value = [TRACES["theirs"]]
    response = client.get("/api/v1/traces", params={"kind": "agent"})
    assert response.status_code == 200
    assert response.json()[0]["steps"][0]["action"] == "search"
    assert "organization_id" not in response.json()[0]
    service.list.assert_called_once_with(READER, False, "agent", 50)

    service.summary.side_effect = AuthorizationDenied("role_denied")
    assert client.get("/observability/summary?scope=organization").status_code == 403
    service.get.side_effect = TraceNotFound()
    assert client.get("/api/v1/traces/missing").status_code == 404

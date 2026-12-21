from unittest.mock import Mock

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient

from eke_ops.api.app import EkeApplication
from eke_ops.api.dependencies import (
    get_chat_service,
    get_document_service,
    get_identity_service,
    get_membership_service,
)
from eke_ops.core.config import Settings
from eke_ops.infrastructure.auth.guard import public, unauthorized
from eke_ops.modules.chatbot.dto import AskResponse
from eke_ops.modules.identity.dto import AuthenticatedAccount
from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.knowledge.graph.controller import get_graph_service
from eke_ops.modules.users.service import IdentityService


@pytest.fixture
def api():
    app = EkeApplication(Settings(env={"DATABASE_URL": "sqlite://"}))
    account = AuthenticatedAccount("account", "user@example.test", "User", "user")
    app.state.services.guard.verify = Mock(return_value=(account, "token-hash"))
    identity = Mock(spec=IdentityService)
    app.dependency_overrides[get_identity_service] = lambda: identity
    audit = Mock()
    app.state.services.audit.record_decision = audit
    services = {
        get_chat_service: Mock(),
        get_document_service: Mock(),
        get_graph_service: Mock(),
        get_membership_service: Mock(),
    }

    def override(service):
        return lambda: service

    for dependency, service in services.items():
        app.dependency_overrides[dependency] = override(service)
    with TestClient(app, headers={"Authorization": "Bearer test-token"}) as client:
        yield client, identity, audit, services


@pytest.mark.parametrize("prefix", ["/api/v1", ""])
def test_chat_authorizes_before_service_call(api, prefix):
    client, identity, audit, services = api
    service = services[get_chat_service]
    service.ask.return_value = AskResponse(answer="Answer", citations=[], answer_mode="extractive")
    denied = Principal("user", "org", "Unknown", frozenset(), frozenset())
    identity.resolve_principal.return_value = denied

    response = client.post(f"{prefix}/chat/ask", json={"question": "Atlas"})
    assert response.status_code == 403
    assert response.json() == {"detail": "document search denied"}
    service.ask.assert_not_called()
    audit.assert_called_once_with(denied, "document:read", "search", None, False, "role_denied")

    allowed = Principal("user", "org", "Employee", frozenset(), frozenset())
    identity.resolve_principal.return_value = allowed
    response = client.post(f"{prefix}/chat/ask", json={"question": "Atlas"})
    assert response.status_code == 200
    assert response.json()["answer"] == "Answer"
    service.ask.assert_called_once()
    assert service.ask.call_args.args[0] == allowed
    assert audit.call_count == 1
    assert identity.resolve_principal.call_count == 2


@pytest.mark.parametrize(
    ("path", "dependency", "method", "action", "resource_type"),
    [
        ("/documents", get_document_service, "list_documents", "document:read", "document_list"),
        ("/graph/explore", get_graph_service, "explore", "graph:read", "graph"),
    ],
)
def test_read_endpoints_deny_before_service_call(
    api, path, dependency, method, action, resource_type
):
    client, identity, audit, services = api
    principal = Principal("user", "org", "Unknown", frozenset(), frozenset())
    identity.resolve_principal.return_value = principal

    assert client.get(f"/api/v1{path}").status_code == 403
    getattr(services[dependency], method).assert_not_called()
    audit.assert_called_once_with(principal, action, resource_type, None, False, "role_denied")


@pytest.mark.parametrize(
    ("method", "suffix", "body", "service_method"),
    [
        ("GET", "", None, "list"),
        ("POST", "", {"email": "member@example.test", "role": "Employee"}, "assign"),
        ("PATCH", "/member", {"role": "Employee"}, "update"),
    ],
)
def test_membership_decorator_denies_cross_tenant_requests(
    api, method, suffix, body, service_method
):
    client, identity, audit, services = api
    principal = Principal("admin", "org", "Organization Admin", frozenset(), frozenset())
    identity.resolve_principal.return_value = principal

    response = client.request(method, f"/api/v1/organizations/other/members{suffix}", json=body)
    assert response.status_code == 403
    assert response.json() == {"detail": "Membership administration denied"}
    getattr(services[get_membership_service], service_method).assert_not_called()
    audit.assert_called_once_with(
        principal, "identity:membership:manage", "organization", "other", False, "tenant_denied"
    )


def test_new_application_routes_require_a_session_unless_public():
    app = EkeApplication(Settings(env={"DATABASE_URL": "sqlite://"}))
    account = AuthenticatedAccount("account", "user@example.test", "User", None)

    def verify(token):
        if token != "valid":
            raise unauthorized("invalid or expired token")
        return account, "token-hash"

    app.state.services.guard.verify = Mock(side_effect=verify)
    router = APIRouter(prefix="/extra")
    private_call = Mock(return_value={"ok": True})

    @router.get("/private")
    async def private():
        return private_call()

    @router.get("/public")
    @public
    def open_endpoint():
        return {"ok": True}

    app.include_router(router)
    with TestClient(app) as client:
        assert client.get("/extra/private").status_code == 401
        assert client.get(
            "/extra/private", headers={"Authorization": "Bearer invalid"}
        ).status_code == 401
        private_call.assert_not_called()
        assert client.get("/extra/public").status_code == 200
        assert client.get(
            "/extra/public", headers={"Authorization": "Bearer invalid"}
        ).status_code == 200
        assert app.state.services.guard.verify.call_count == 1

        assert client.get(
            "/extra/private", headers={"Authorization": "Bearer valid"}
        ).status_code == 200
        private_call.assert_called_once()
        paths = client.get("/openapi.json").json()["paths"]
        assert "security" in paths["/extra/private"]["get"]
        assert "security" not in paths["/extra/public"]["get"]

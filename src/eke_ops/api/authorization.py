"""Apply authentication and organization-level permissions to API routes."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request

from eke_ops.api.dependencies import get_identity_service, get_services
from eke_ops.api.route_policy import RoutePolicy
from eke_ops.infrastructure.auth.guard import authenticate, is_public
from eke_ops.modules.agents.controller import AgentController
from eke_ops.modules.chatbot.controller import ChatController
from eke_ops.modules.experiments.controller import ExperimentController
from eke_ops.modules.identity.dto import DocumentScope
from eke_ops.modules.identity.policy import AuthorizationDenied, require_authorization
from eke_ops.modules.knowledge.controller import DocumentController
from eke_ops.modules.knowledge.graph.controller import GraphController
from eke_ops.modules.retrieval.controller import SearchController
from eke_ops.modules.users.controller import get_demo_principal
from eke_ops.modules.users.membership_controller import MembershipController
from eke_ops.modules.users.service import IdentityService

MEMBERSHIP_POLICY = RoutePolicy(
    "identity:membership:manage",
    "organization",
    "Membership administration denied",
    organization_parameter="organization_id",
)

EXPERIMENT_POLICY = RoutePolicy("experiment:run", "experiment", "experiment access denied")

# Match controller functions so both versioned and compatibility routes share a policy.
# Resource-specific checks remain in the services that load the corresponding resource.
ROUTE_POLICIES = {
    ChatController.ask: RoutePolicy("document:read", "search", "document search denied"),
    AgentController.ask: RoutePolicy("document:read", "agent", "document search denied"),
    SearchController.search: RoutePolicy("document:read", "search", "document search denied"),
    DocumentController.list_documents: RoutePolicy(
        "document:read", "document_list", "document listing denied"
    ),
    GraphController.explore: RoutePolicy("graph:read", "graph", "Graph access denied"),
    MembershipController.members: MEMBERSHIP_POLICY,
    MembershipController.assign: MEMBERSHIP_POLICY,
    MembershipController.update: MEMBERSHIP_POLICY,
    **{
        getattr(ExperimentController, name): EXPERIMENT_POLICY
        for name in (
            "list_experiments",
            "create_experiment",
            "get_experiment",
            "list_runs",
            "create_run",
            "get_run",
            "run_events",
            "results",
            "validate_dataset",
        )
    },
}


def authorize_request(
    request: Request,
    _authenticated: Annotated[None, Depends(authenticate)],
    identity: Annotated[IdentityService, Depends(get_identity_service)],
) -> None:
    """Require a valid session by default, then enforce any route-level policy."""
    endpoint = request.scope.get("endpoint")
    if is_public(endpoint):
        return

    policy = ROUTE_POLICIES.get(getattr(endpoint, "__func__", endpoint))
    if policy is None:
        return

    principal = get_demo_principal(request, identity)
    organization_id = (
        request.path_params[policy.organization_parameter]
        if policy.organization_parameter
        else principal.organization_id
    )
    scope = DocumentScope(organization_id, organization_id)
    try:
        require_authorization(principal, policy.action, scope)
    except AuthorizationDenied as exc:
        get_services(request).audit.record_decision(
            principal,
            policy.action,
            policy.resource_type,
            organization_id if policy.organization_parameter else None,
            False,
            exc.reason,
        )
        raise HTTPException(403, policy.detail) from exc

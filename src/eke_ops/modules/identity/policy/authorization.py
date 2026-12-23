from collections.abc import Callable, Mapping
from functools import wraps
from typing import Any, Concatenate

from .access_resource import Resource
from .authorization_denied import AuthorizationDenied
from .principal import Principal


def _value(resource: Resource, key: str) -> Any:
    return resource.get(key) if isinstance(resource, Mapping) else getattr(resource, key, None)


READ_ACTIONS = frozenset({"document:read", "document:search", "document:chat", "graph:read"})
WRITE_ACTIONS = frozenset(
    {
        "document:write",
        "document:ingest",
        "document:version",
        "document:publish",
        "document:archive",
    }
)
ADMIN_ACTIONS = frozenset(
    {"document:access:manage", "identity:membership:manage", "experiment:run", "trace:read"}
)


def erp_area(area: str, *levels: str) -> frozenset[str]:
    """ERP permissions follow ERPNext modules: `<area>:read`, `<area>:write`, `<area>:submit`."""
    return frozenset(f"{area}:{level}" for level in levels or ("read", "write", "submit"))


# `erp:read` lists companies and masters; `erp:masters` edits customers, suppliers and
# items; `erp:setup` manages companies, accounts and warehouses.
ERP_BASE = frozenset({"erp:read", "erp:masters"})
ERP_ACTIONS = (
    ERP_BASE
    | {"erp:setup"}
    | erp_area("selling")
    | erp_area("buying")
    | erp_area("stock")
    | erp_area("accounts")
)
ROLE_PERMISSIONS = {
    "Platform Admin": READ_ACTIONS | WRITE_ACTIONS | ADMIN_ACTIONS | ERP_ACTIONS,
    "Organization Admin": READ_ACTIONS | WRITE_ACTIONS | ADMIN_ACTIONS | ERP_ACTIONS,
    "Knowledge Manager": READ_ACTIONS | WRITE_ACTIONS | {"experiment:run"},
    "AI Engineer": READ_ACTIONS | {"experiment:run", "trace:read"},
    "Evaluator": READ_ACTIONS | {"experiment:run"},
    "Employee": READ_ACTIONS,
    "Accounts Manager": READ_ACTIONS
    | ERP_BASE
    | erp_area("accounts")
    | erp_area("selling", "read")
    | erp_area("buying", "read")
    | erp_area("stock", "read"),
    "Sales Manager": READ_ACTIONS
    | ERP_BASE
    | erp_area("selling")
    | erp_area("stock", "read")
    | erp_area("accounts", "read"),
    "Purchase Manager": READ_ACTIONS
    | ERP_BASE
    | erp_area("buying")
    | erp_area("stock", "read")
    | erp_area("accounts", "read"),
    "Stock Manager": READ_ACTIONS
    | ERP_BASE
    | erp_area("stock")
    | erp_area("selling", "read")
    | erp_area("buying", "read"),
}


def check_authorization(principal: Principal, action: str, resource: Resource) -> tuple[bool, str]:
    """Deny by default; return a stable reason suitable for an audit event."""
    if action not in ROLE_PERMISSIONS.get(principal.role, frozenset()):
        return False, "role_denied"
    if _value(resource, "organization_id") != principal.organization_id:
        return False, "tenant_denied"
    if _value(resource, "workspace_organization_id") != principal.organization_id:
        return False, "workspace_denied"
    if action in READ_ACTIONS | WRITE_ACTIONS | {"document:access:manage"}:
        if (
            action in READ_ACTIONS | WRITE_ACTIONS
            and action != "document:archive"
            and _value(resource, "archived")
        ):
            return False, "archived"
        classification = _value(resource, "classification")
        if classification not in {"internal", "confidential"}:
            return False, "classification_denied"
        departments = set(_value(resource, "departments") or ())
        projects = set(_value(resource, "projects") or ())
        if classification == "confidential" and not departments:
            return False, "classification_denied"
        if departments and not departments.intersection(principal.departments):
            return False, "department_denied"
        if projects and not projects.intersection(principal.projects):
            return False, "project_denied"
        if action != "document:access:manage" and _value(resource, "restricted_access"):
            if principal.user_id not in (_value(resource, "granted_users") or ()):
                return False, "grant_denied"
    return True, "allowed"


def require_authorization(principal: Principal, action: str, resource: Resource) -> None:
    """Raise the policy denial before an operation can access the resource."""
    allowed, reason = check_authorization(principal, action, resource)
    if not allowed:
        raise AuthorizationDenied(reason)


def authorize[**P, R](
    action: str,
) -> Callable[
    [Callable[Concatenate[Principal, Resource, P], R]],
    Callable[Concatenate[Principal, Resource, P], R],
]:
    """Guard a synchronous operation whose first arguments are principal and resource."""

    def decorate(
        func: Callable[Concatenate[Principal, Resource, P], R],
    ) -> Callable[Concatenate[Principal, Resource, P], R]:
        @wraps(func)
        def wrapper(
            principal: Principal, resource: Resource, *args: P.args, **kwargs: P.kwargs
        ) -> R:
            require_authorization(principal, action, resource)
            return func(principal, resource, *args, **kwargs)

        return wrapper

    return decorate

from collections.abc import Callable, Mapping
from functools import wraps
from typing import Any, Concatenate

from .access_resource import Resource
from .authorization_denied import AuthorizationDenied
from .principal import Principal


def _value(resource: Resource, key: str) -> Any:
    return resource.get(key) if isinstance(resource, Mapping) else getattr(resource, key, None)


ROLE_PERMISSIONS = {
    "Platform Admin": frozenset(
        {"document:read", "document:write", "experiment:run", "trace:read"}
    ),
    "Organization Admin": frozenset(
        {"document:read", "document:write", "experiment:run", "trace:read"}
    ),
    "Knowledge Manager": frozenset({"document:read", "document:write", "experiment:run"}),
    "AI Engineer": frozenset({"document:read", "experiment:run", "trace:read"}),
    "Evaluator": frozenset({"document:read", "experiment:run"}),
    "Employee": frozenset({"document:read"}),
}


def check_authorization(principal: Principal, action: str, resource: Resource) -> tuple[bool, str]:
    """Deny by default; return a stable reason suitable for an audit event."""
    if action not in ROLE_PERMISSIONS.get(principal.role, frozenset()):
        return False, "role_denied"
    if _value(resource, "organization_id") != principal.organization_id:
        return False, "tenant_denied"
    if _value(resource, "workspace_organization_id") != principal.organization_id:
        return False, "workspace_denied"
    if action == "document:read":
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
    return True, "allowed"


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
            allowed, reason = check_authorization(principal, action, resource)
            if not allowed:
                raise AuthorizationDenied(reason)
            return func(principal, resource, *args, **kwargs)

        return wrapper

    return decorate

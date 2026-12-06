"""Role and resource access rules shared by application entry points."""

from dataclasses import dataclass
from functools import wraps
from typing import Mapping, Any, Callable, Concatenate, ParamSpec, TypeVar


ROLE_PERMISSIONS = {
    "Platform Admin": frozenset({"document:read", "document:write", "experiment:run", "trace:read"}),
    "Organization Admin": frozenset({"document:read", "document:write", "experiment:run", "trace:read"}),
    "Knowledge Manager": frozenset({"document:read", "document:write", "experiment:run"}),
    "AI Engineer": frozenset({"document:read", "experiment:run", "trace:read"}),
    "Evaluator": frozenset({"document:read", "experiment:run"}),
    "Employee": frozenset({"document:read"}),
}


@dataclass(frozen=True)
class Principal:
    user_id: str
    organization_id: str
    role: str
    departments: frozenset[str]
    projects: frozenset[str]


def check_authorization(principal: Principal, action: str, resource: Mapping[str, Any]) -> tuple[bool, str]:
    """Deny by default; return a stable reason suitable for an audit event."""
    if action not in ROLE_PERMISSIONS.get(principal.role, frozenset()):
        return False, "role_denied"
    if resource.get("organization_id") != principal.organization_id:
        return False, "tenant_denied"
    if resource.get("workspace_organization_id") != principal.organization_id:
        return False, "workspace_denied"
    if action == "document:read":
        classification = resource.get("classification")
        if classification not in {"internal", "confidential"}:
            return False, "classification_denied"
        departments = set(resource.get("departments") or ())
        projects = set(resource.get("projects") or ())
        if classification == "confidential" and not departments:
            return False, "classification_denied"
        if departments and not departments.intersection(principal.departments):
            return False, "department_denied"
        if projects and not projects.intersection(principal.projects):
            return False, "project_denied"
    return True, "allowed"


class AuthorizationDenied(Exception):
    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


P = ParamSpec("P")
R = TypeVar("R")


def authorize(action: str) -> Callable[
    [Callable[Concatenate[Principal, Mapping[str, Any], P], R]],
    Callable[Concatenate[Principal, Mapping[str, Any], P], R],
]:
    """Guard a synchronous operation whose first arguments are principal and resource."""
    def decorate(func: Callable[Concatenate[Principal, Mapping[str, Any], P], R]):
        @wraps(func)
        def wrapper(principal: Principal, resource: Mapping[str, Any], *args: P.args, **kwargs: P.kwargs) -> R:
            allowed, reason = check_authorization(principal, action, resource)
            if not allowed:
                raise AuthorizationDenied(reason)
            return func(principal, resource, *args, **kwargs)
        return wrapper
    return decorate

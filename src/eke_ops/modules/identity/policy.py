"""Role and resource access rules shared by application entry points."""

from dataclasses import dataclass
from functools import wraps
from typing import Mapping, Any, Callable, Concatenate, ParamSpec, Protocol, TypeVar

class AccessResource(Protocol):
    """Attributes needed to enforce document access policies."""
    organization_id: str
    workspace_organization_id: str
    classification: str
    departments: tuple[str, ...]
    projects: tuple[str, ...]


Resource = AccessResource | Mapping[str, Any]


def _value(resource: Resource, key: str) -> Any:
    return resource.get(key) if isinstance(resource, Mapping) else getattr(resource, key, None)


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


class AuthorizationDenied(Exception):
    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


P = ParamSpec("P")
R = TypeVar("R")


def authorize(action: str) -> Callable[
    [Callable[Concatenate[Principal, Resource, P], R]],
    Callable[Concatenate[Principal, Resource, P], R],
]:
    """Guard a synchronous operation whose first arguments are principal and resource."""
    def decorate(func: Callable[Concatenate[Principal, Resource, P], R]):
        @wraps(func)
        def wrapper(principal: Principal, resource: Resource, *args: P.args, **kwargs: P.kwargs) -> R:
            allowed, reason = check_authorization(principal, action, resource)
            if not allowed:
                raise AuthorizationDenied(reason)
            return func(principal, resource, *args, **kwargs)
        return wrapper
    return decorate

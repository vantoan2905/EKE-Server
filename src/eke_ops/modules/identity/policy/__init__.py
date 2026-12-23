"""Role and resource access rules shared by application entry points."""

from .access_resource import AccessResource, Resource
from .authorization import ROLE_PERMISSIONS, authorize, check_authorization, require_authorization
from .authorization_denied import AuthorizationDenied
from .principal import Principal

__all__ = [
    "AccessResource",
    "Resource",
    "ROLE_PERMISSIONS",
    "Principal",
    "check_authorization",
    "AuthorizationDenied",
    "authorize",
    "require_authorization",
]

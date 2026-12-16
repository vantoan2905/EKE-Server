"""Resolve account identity for document access."""

from .identity_error import IdentityError
from .identity_service import IdentityService

__all__ = ["IdentityError", "IdentityService"]

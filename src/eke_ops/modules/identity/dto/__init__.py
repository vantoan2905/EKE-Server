"""Identity data passed between authentication and application layers."""

from .authenticated_account import AuthenticatedAccount
from .document_scope import DocumentScope

__all__ = ["AuthenticatedAccount", "DocumentScope"]

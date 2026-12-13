"""Resolve account identity for document access."""
from eke_ops.core.config import settings
from eke_ops.modules.identity.dto import AuthenticatedAccount
from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.users import repository


class IdentityError(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def resolve_principal(account: AuthenticatedAccount) -> Principal:
    if not settings.enable_demo_auth:
        raise IdentityError("not_configured")
    if not account.user_id:
        raise IdentityError("unlinked")
    principal = repository.find_principal(account.user_id)
    if principal is None:
        raise IdentityError("unknown")
    return principal

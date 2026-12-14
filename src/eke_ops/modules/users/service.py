"""Resolve account identity for document access."""
from collections.abc import Callable
from dataclasses import dataclass

from eke_ops.modules.identity.dto import AuthenticatedAccount
from eke_ops.modules.identity.policy import Principal


class IdentityError(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class IdentityService:
    enabled: bool
    find_principal: Callable[[str], Principal | None]

    def resolve_principal(self, account: AuthenticatedAccount) -> Principal:
        if not self.enabled:
            raise IdentityError("not_configured")
        if not account.user_id:
            raise IdentityError("unlinked")
        principal = self.find_principal(account.user_id)
        if principal is None:
            raise IdentityError("unknown")
        return principal

from collections.abc import Callable

from eke_ops.modules.identity.dto import AuthenticatedAccount
from eke_ops.modules.identity.policy import Principal

from .identity_error import IdentityError


class IdentityService:
    def __init__(self, enabled: bool, find_principal: Callable[[str], Principal | None]) -> None:
        self.enabled = enabled
        self.find_principal = find_principal

    def resolve_principal(self, account: AuthenticatedAccount) -> Principal:
        if not self.enabled:
            raise IdentityError("not_configured")
        if not account.user_id:
            raise IdentityError("unlinked")
        principal = self.find_principal(account.user_id)
        if principal is None:
            raise IdentityError("unknown")
        return principal

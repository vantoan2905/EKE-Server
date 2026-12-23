from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from eke_ops.modules.erp.core import ErpValidationError

from .account import Account


@dataclass(frozen=True)
class AccountBook:
    """A company's default accounts by role, used when documents post to the ledger."""

    company_id: str
    accounts: Mapping[str, str]

    @classmethod
    def of(cls, company_id: str, accounts: Iterable[Account]) -> "AccountBook":
        return cls(company_id, {a.role: a.id for a in accounts if a.role and not a.is_group})

    def __getitem__(self, role: str) -> str:
        try:
            return self.accounts[role]
        except KeyError:
            raise ErpValidationError(f"the company has no default {role} account") from None

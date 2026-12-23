from dataclasses import dataclass


@dataclass(frozen=True)
class Account:
    """A ledger or group account. `role` marks the company's default account for a purpose."""

    id: str
    organization_id: str
    company_id: str
    name: str
    root_type: str
    parent_id: str | None = None
    account_type: str = ""
    is_group: bool = False
    role: str | None = None

    @property
    def balance_must_be(self) -> str:
        """Assets and expenses carry debit balances; the others carry credit balances."""
        return "debit" if self.root_type in {"Asset", "Expense"} else "credit"

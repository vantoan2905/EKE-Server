from decimal import Decimal

from pydantic import BaseModel


class TrialBalanceRow(BaseModel):
    """Balances are signed: positive for debit, negative for credit."""

    account_id: str
    account: str
    root_type: str
    opening: Decimal
    debit: Decimal
    credit: Decimal
    closing: Decimal

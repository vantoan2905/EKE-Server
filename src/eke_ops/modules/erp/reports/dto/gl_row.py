from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class GlRow(BaseModel):
    id: int
    posting_date: date
    account_id: str
    account: str
    debit: Decimal
    credit: Decimal
    party_type: str | None
    party_id: str | None
    voucher_type: str
    voucher_id: str
    voucher_name: str
    against_voucher_id: str | None
    is_cancelled: bool

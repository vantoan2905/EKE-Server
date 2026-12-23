from dataclasses import dataclass
from decimal import Decimal

from eke_ops.modules.erp.core.numbers import ZERO


@dataclass(frozen=True)
class GlEntry:
    account_id: str
    debit: Decimal = ZERO
    credit: Decimal = ZERO
    party_type: str | None = None
    party_id: str | None = None
    against_voucher_id: str | None = None
    remarks: str = ""

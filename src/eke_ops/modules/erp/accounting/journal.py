from collections import defaultdict
from decimal import Decimal

from eke_ops.modules.erp.core import ErpValidationError, money
from eke_ops.modules.erp.core.numbers import ZERO

from .gl_entry import GlEntry

Key = tuple[str, str | None, str | None, str | None]


class Journal:
    """Collect the debits and credits of one voucher and post them only if they balance.

    Entries for the same account, party and invoice are merged and netted, as in
    ERPNext, so a voucher never debits and credits the same account line.
    """

    def __init__(self) -> None:
        self._amounts: dict[Key, Decimal] = defaultdict(lambda: ZERO)

    def debit(
        self,
        account_id: str,
        amount: Decimal,
        party: tuple[str, str] | None = None,
        against: str | None = None,
    ) -> "Journal":
        party_type, party_id = party or (None, None)
        self._amounts[(account_id, party_type, party_id, against)] += money(amount)
        return self

    def credit(
        self,
        account_id: str,
        amount: Decimal,
        party: tuple[str, str] | None = None,
        against: str | None = None,
    ) -> "Journal":
        return self.debit(account_id, -money(amount), party, against)

    def entries(self) -> list[GlEntry]:
        entries = [
            GlEntry(
                account_id=account_id,
                debit=amount if amount > 0 else ZERO,
                credit=-amount if amount < 0 else ZERO,
                party_type=party_type,
                party_id=party_id,
                against_voucher_id=against,
            )
            for (account_id, party_type, party_id, against), amount in self._amounts.items()
            if amount != 0
        ]
        debit = sum((entry.debit for entry in entries), ZERO)
        credit = sum((entry.credit for entry in entries), ZERO)
        if debit != credit:
            raise ErpValidationError(f"debit {debit} and credit {credit} are not equal")
        return entries

from collections.abc import Sequence

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models import ErpGlEntry
from eke_ops.modules.erp.core.voucher import Voucher

from .gl_entry import GlEntry


class SqlLedger:
    def __init__(self, session: Session) -> None:
        self.session = session

    def post(self, voucher: Voucher, entries: Sequence[GlEntry]) -> None:
        self.session.add_all(
            ErpGlEntry(
                organization_id=voucher.organization_id,
                company_id=voucher.company_id,
                account_id=entry.account_id,
                posting_date=voucher.posting_date,
                debit=entry.debit,
                credit=entry.credit,
                party_type=entry.party_type,
                party_id=entry.party_id,
                voucher_type=voucher.doctype,
                voucher_id=voucher.id,
                against_voucher_id=entry.against_voucher_id,
                remarks=entry.remarks,
            )
            for entry in entries
        )
        self.session.flush()

    def reverse(self, voucher: Voucher) -> None:
        originals = self.session.scalars(
            select(ErpGlEntry).where(
                ErpGlEntry.voucher_id == voucher.id, ErpGlEntry.is_cancelled.is_(False)
            )
        ).all()
        self.session.add_all(
            ErpGlEntry(
                organization_id=row.organization_id,
                company_id=row.company_id,
                account_id=row.account_id,
                posting_date=row.posting_date,
                debit=row.credit,
                credit=row.debit,
                party_type=row.party_type,
                party_id=row.party_id,
                voucher_type=row.voucher_type,
                voucher_id=row.voucher_id,
                against_voucher_id=row.against_voucher_id,
                is_cancelled=True,
                remarks="cancellation",
            )
            for row in originals
        )
        self.session.execute(
            update(ErpGlEntry)
            .where(ErpGlEntry.id.in_([row.id for row in originals]))
            .values(is_cancelled=True)
        )
        self.session.flush()

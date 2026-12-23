from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from eke_ops.modules.erp.core import DocStatus, Voucher
from eke_ops.modules.erp.core.numbers import ZERO

from .document_line import DocumentLine


@dataclass
class TransactionDocument:
    """Any ERP transaction; the doctype decides which fields apply and how it posts."""

    id: str
    organization_id: str
    company_id: str
    doctype: str
    posting_date: date
    name: str = ""
    docstatus: DocStatus = DocStatus.DRAFT
    status: str = "Draft"
    party_type: str | None = None
    party_id: str | None = None
    due_date: date | None = None
    tax_rate: Decimal = ZERO
    net_total: Decimal = ZERO
    tax_total: Decimal = ZERO
    grand_total: Decimal = ZERO
    outstanding_amount: Decimal = ZERO
    payment_type: str | None = None
    paid_amount: Decimal = ZERO
    account_id: str | None = None
    stock_entry_type: str | None = None
    amended_from: str | None = None
    remarks: str = ""
    created_by_user_id: str | None = None
    created_at: datetime | None = None
    modified_at: datetime | None = None
    lines: list[DocumentLine] = field(default_factory=list)

    @property
    def voucher(self) -> Voucher:
        return Voucher(
            self.organization_id, self.company_id, self.doctype, self.id, self.posting_date
        )

    @property
    def party(self) -> tuple[str, str] | None:
        return (self.party_type, self.party_id) if self.party_type and self.party_id else None

    def line(self, line_id: str | None) -> DocumentLine | None:
        return next((line for line in self.lines if line.id == line_id), None)

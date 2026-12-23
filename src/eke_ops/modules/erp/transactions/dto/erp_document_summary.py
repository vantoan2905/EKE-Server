from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel

from ..transaction_document import TransactionDocument


class ErpDocumentSummary(BaseModel):
    id: str
    doctype: str
    name: str
    docstatus: int
    status: str
    company_id: str
    party_type: str | None
    party_id: str | None
    posting_date: date
    due_date: date | None
    grand_total: Decimal
    outstanding_amount: Decimal
    modified_at: datetime | None

    @classmethod
    def of(cls, document: TransactionDocument) -> "ErpDocumentSummary":
        return cls.model_validate(document, from_attributes=True)

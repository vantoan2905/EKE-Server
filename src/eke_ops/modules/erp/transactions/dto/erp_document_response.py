from decimal import Decimal

from ..transaction_document import TransactionDocument
from .erp_document_summary import ErpDocumentSummary
from .erp_line_response import ErpLineResponse


class ErpDocumentResponse(ErpDocumentSummary):
    tax_rate: Decimal
    net_total: Decimal
    tax_total: Decimal
    payment_type: str | None
    paid_amount: Decimal
    account_id: str | None
    stock_entry_type: str | None
    amended_from: str | None
    remarks: str
    created_by_user_id: str | None
    lines: list[ErpLineResponse]

    @classmethod
    def of(cls, document: TransactionDocument) -> "ErpDocumentResponse":
        values = ErpDocumentSummary.of(document).model_dump()
        return cls(
            **values,
            **{
                name: getattr(document, name)
                for name in cls.model_fields
                if name not in values and name != "lines"
            },
            lines=[ErpLineResponse.of(line) for line in document.lines],
        )

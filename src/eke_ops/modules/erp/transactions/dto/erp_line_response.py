from decimal import Decimal

from pydantic import BaseModel

from ..document_line import DocumentLine


class ErpLineResponse(BaseModel):
    id: str
    idx: int
    item_id: str | None
    qty: Decimal
    rate: Decimal | None
    amount: Decimal
    warehouse_id: str | None
    target_warehouse_id: str | None
    source_document_id: str | None
    source_line_id: str | None
    fulfilled_qty: Decimal
    billed_qty: Decimal

    @classmethod
    def of(cls, line: DocumentLine) -> "ErpLineResponse":
        return cls.model_validate(line, from_attributes=True)

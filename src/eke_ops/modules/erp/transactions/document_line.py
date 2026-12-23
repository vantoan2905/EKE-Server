from dataclasses import dataclass
from decimal import Decimal

from eke_ops.modules.erp.core.numbers import ZERO


@dataclass
class DocumentLine:
    """An item line, or for a payment entry, an allocation against an invoice.

    `fulfilled_qty` is the quantity carried into the next stage: ordered for a
    quotation, delivered for a sales order and received for a purchase order.
    `billed_qty` is the quantity invoiced against an order line.
    """

    id: str
    idx: int
    item_id: str | None = None
    qty: Decimal = ZERO
    rate: Decimal | None = None
    amount: Decimal = ZERO
    warehouse_id: str | None = None
    target_warehouse_id: str | None = None
    source_document_id: str | None = None
    source_line_id: str | None = None
    fulfilled_qty: Decimal = ZERO
    billed_qty: Decimal = ZERO

    def remaining(self, field: str) -> Decimal:
        return self.qty - getattr(self, field)

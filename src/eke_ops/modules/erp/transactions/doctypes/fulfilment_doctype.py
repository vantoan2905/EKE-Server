from datetime import date
from typing import ClassVar

from eke_ops.modules.erp.accounting.journal import Journal
from eke_ops.modules.erp.core.numbers import ZERO
from eke_ops.modules.erp.stock.stock_move import StockMove

from ..document_context import DocumentContext
from ..transaction_document import TransactionDocument
from .item_doctype import ItemDocType


class FulfilmentDocType(ItemDocType):
    """A delivery note or purchase receipt: moves stock and posts its value.

    The stock value changed is posted against `counter_role`: cost of goods sold
    for deliveries, stock received but not billed for receipts.
    """

    requires_warehouse = True
    tracks = "fulfilled_qty"
    counter_role: ClassVar[str]

    def on_submit(self, document: TransactionDocument, context: DocumentContext) -> None:
        super().on_submit(document, context)
        value = ZERO
        for line in document.lines:
            item = context.masters.item(line.item_id)
            if not item.is_stock_item:
                continue
            change = context.stock.move(
                document.voucher,
                StockMove(
                    item.id,
                    line.warehouse_id,
                    line.qty * self.side.stock_direction,
                    incoming_rate=line.rate,
                    line_id=line.id,
                ),
            )
            value += change.value_difference
        journal = Journal()
        journal.debit(context.accounts["stock"], value)
        journal.credit(context.accounts[self.counter_role], value)
        if entries := journal.entries():
            context.ledger.post(document.voucher, entries)

    def on_cancel(self, document: TransactionDocument, context: DocumentContext) -> None:
        super().on_cancel(document, context)
        context.stock.reverse(document.voucher)
        context.ledger.reverse(document.voucher)

    def submitted_status(self, document: TransactionDocument, today: date) -> str:
        return "Completed"

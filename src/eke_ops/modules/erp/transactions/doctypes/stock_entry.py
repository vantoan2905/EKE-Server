from decimal import Decimal

from eke_ops.modules.erp.accounting.journal import Journal
from eke_ops.modules.erp.core import ErpValidationError, money
from eke_ops.modules.erp.core.numbers import ZERO
from eke_ops.modules.erp.masters.item import Item
from eke_ops.modules.erp.stock.moving_average import RATE
from eke_ops.modules.erp.stock.stock_move import StockMove

from ..document_context import DocumentContext
from ..document_line import DocumentLine
from ..transaction_document import TransactionDocument
from .item_doctype import ItemDocType
from .trade_side import BUYING

RECEIPT = "Material Receipt"
ISSUE = "Material Issue"
TRANSFER = "Material Transfer"


class StockEntry(ItemDocType):
    """Receive, issue or transfer stock without a party, against stock adjustment.

    `warehouse_id` is the source and `target_warehouse_id` the target. Issues and
    transfers are valued at the source's moving average when submitted.
    """

    slug = "stock-entry"
    title = "Stock Entry"
    prefix = "STE"
    area = "stock"
    side = BUYING
    party_type = None

    def validate_lines(self, document: TransactionDocument, context: DocumentContext) -> None:
        if document.stock_entry_type not in {RECEIPT, ISSUE, TRANSFER}:
            raise ErpValidationError("choose a stock entry type")
        document.tax_rate = ZERO
        super().validate_lines(document, context)

    def validate_warehouses(
        self,
        document: TransactionDocument,
        line: DocumentLine,
        item: Item,
        context: DocumentContext,
    ) -> None:
        if not item.is_stock_item:
            raise ErpValidationError(f"row {line.idx}: {item.code} is not a stock item")
        kind = document.stock_entry_type
        default = context.company.default_warehouse_id
        source = None if kind == RECEIPT else line.warehouse_id or default
        target = None if kind == ISSUE else line.target_warehouse_id or default
        if kind != RECEIPT and not source:
            raise ErpValidationError(f"row {line.idx}: a source warehouse is required")
        if kind != ISSUE and not target:
            raise ErpValidationError(f"row {line.idx}: a target warehouse is required")
        if kind == TRANSFER and source == target:
            raise ErpValidationError(f"row {line.idx}: source and target must differ")
        for warehouse_id in (source, target):
            if warehouse_id:
                context.warehouse(warehouse_id)
        line.warehouse_id, line.target_warehouse_id = source, target

    def default_rate(self, item: Item, line: DocumentLine, context: DocumentContext) -> Decimal:
        if line.warehouse_id:
            return context.stock.balance(item.id, line.warehouse_id).valuation_rate
        return item.buying_rate

    def on_submit(self, document: TransactionDocument, context: DocumentContext) -> None:
        voucher = document.voucher
        value = ZERO
        for line in document.lines:
            moved = None
            if line.warehouse_id:
                moved = context.stock.move(
                    voucher, StockMove(line.item_id, line.warehouse_id, -line.qty, line_id=line.id)
                ).value_difference
                line.rate = (-moved / line.qty).quantize(RATE)
                line.amount = -moved
                value += moved
            if line.target_warehouse_id:
                arrived = context.stock.move(
                    voucher,
                    StockMove(
                        line.item_id,
                        line.target_warehouse_id,
                        line.qty,
                        incoming_rate=line.rate,
                        incoming_value=-moved if moved is not None else None,
                        line_id=line.id,
                    ),
                ).value_difference
                line.amount = money(arrived)
                value += arrived
        self.compute_totals(document)
        journal = Journal()
        journal.debit(context.accounts["stock"], value)
        journal.credit(context.accounts["stock_adjustment"], value)
        if entries := journal.entries():
            context.ledger.post(voucher, entries)

    def on_cancel(self, document: TransactionDocument, context: DocumentContext) -> None:
        context.stock.reverse(document.voucher)
        context.ledger.reverse(document.voucher)

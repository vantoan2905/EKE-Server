from eke_ops.modules.erp.masters.item import Item

from ..document_context import DocumentContext
from .invoice_doctype import InvoiceDocType
from .trade_side import BUYING


class PurchaseInvoice(InvoiceDocType):
    slug = "purchase-invoice"
    title = "Purchase Invoice"
    prefix = "PINV"
    area = "accounts"
    side = BUYING
    sources = ("purchase-order",)

    def line_account(self, item: Item, context: DocumentContext) -> str:
        """Stock items clear the receipt's liability; other items are expensed."""
        return context.accounts["srbnb" if item.is_stock_item else "expense"]

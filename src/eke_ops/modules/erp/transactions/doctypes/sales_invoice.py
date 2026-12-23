from eke_ops.modules.erp.masters.item import Item

from ..document_context import DocumentContext
from .invoice_doctype import InvoiceDocType
from .trade_side import SELLING


class SalesInvoice(InvoiceDocType):
    slug = "sales-invoice"
    title = "Sales Invoice"
    prefix = "SINV"
    area = "accounts"
    side = SELLING
    sources = ("sales-order",)

    def line_account(self, item: Item, context: DocumentContext) -> str:
        return context.accounts["income"]

from collections.abc import Iterable

from eke_ops.modules.erp.core import ErpNotFound

from .delivery_note import DeliveryNote
from .doctype import DocType
from .payment_entry import PaymentEntry
from .purchase_invoice import PurchaseInvoice
from .purchase_order import PurchaseOrder
from .purchase_receipt import PurchaseReceipt
from .quotation import Quotation
from .sales_invoice import SalesInvoice
from .sales_order import SalesOrder
from .stock_entry import StockEntry


class DocTypeRegistry:
    def __init__(self, doctypes: Iterable[DocType]) -> None:
        self._doctypes = {doctype.slug: doctype for doctype in doctypes}

    @classmethod
    def standard(cls) -> "DocTypeRegistry":
        return cls(
            (
                Quotation(),
                SalesOrder(),
                DeliveryNote(),
                SalesInvoice(),
                PurchaseOrder(),
                PurchaseReceipt(),
                PurchaseInvoice(),
                StockEntry(),
                PaymentEntry(),
            )
        )

    def __getitem__(self, slug: str) -> DocType:
        try:
            return self._doctypes[slug]
        except KeyError:
            raise ErpNotFound(f"unknown document type {slug}") from None

    def __iter__(self):
        return iter(self._doctypes.values())

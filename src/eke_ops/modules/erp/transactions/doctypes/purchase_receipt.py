from .fulfilment_doctype import FulfilmentDocType
from .trade_side import BUYING


class PurchaseReceipt(FulfilmentDocType):
    slug = "purchase-receipt"
    title = "Purchase Receipt"
    prefix = "PR"
    area = "stock"
    side = BUYING
    sources = ("purchase-order",)
    counter_role = "srbnb"

from .order_doctype import OrderDocType
from .trade_side import BUYING


class PurchaseOrder(OrderDocType):
    slug = "purchase-order"
    title = "Purchase Order"
    prefix = "PO"
    area = "buying"
    side = BUYING
    fulfil_label = "Receive"

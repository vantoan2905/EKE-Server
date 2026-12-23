from .fulfilment_doctype import FulfilmentDocType
from .trade_side import SELLING


class DeliveryNote(FulfilmentDocType):
    slug = "delivery-note"
    title = "Delivery Note"
    prefix = "DN"
    area = "stock"
    side = SELLING
    sources = ("sales-order",)
    counter_role = "cogs"

from .order_doctype import OrderDocType
from .trade_side import SELLING


class SalesOrder(OrderDocType):
    slug = "sales-order"
    title = "Sales Order"
    prefix = "SO"
    area = "selling"
    side = SELLING
    sources = ("quotation",)
    tracks = "fulfilled_qty"
    fulfil_label = "Deliver"

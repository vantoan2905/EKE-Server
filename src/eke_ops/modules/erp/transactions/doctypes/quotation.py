from datetime import date

from ..transaction_document import TransactionDocument
from .item_doctype import ItemDocType
from .trade_side import SELLING


class Quotation(ItemDocType):
    slug = "quotation"
    title = "Quotation"
    prefix = "QTN"
    area = "selling"
    side = SELLING

    def submitted_status(self, document: TransactionDocument, today: date) -> str:
        ordered = [line.fulfilled_qty >= line.qty for line in document.lines]
        if all(ordered):
            return "Ordered"
        return "Partially Ordered" if any(line.fulfilled_qty for line in document.lines) else "Open"

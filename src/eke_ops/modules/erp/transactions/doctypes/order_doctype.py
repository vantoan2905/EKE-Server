from datetime import date
from typing import ClassVar

from ..transaction_document import TransactionDocument
from .item_doctype import ItemDocType


class OrderDocType(ItemDocType):
    """A sales or purchase order: no postings, it tracks delivery and billing per line."""

    fulfil_label: ClassVar[str]

    def submitted_status(self, document: TransactionDocument, today: date) -> str:
        fulfilled = all(line.fulfilled_qty >= line.qty for line in document.lines)
        billed = all(line.billed_qty >= line.qty for line in document.lines)
        if fulfilled and billed:
            return "Completed"
        if fulfilled:
            return "To Bill"
        if billed:
            return f"To {self.fulfil_label}"
        return f"To {self.fulfil_label} and Bill"

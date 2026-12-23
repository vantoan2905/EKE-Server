from abc import abstractmethod
from datetime import date

from eke_ops.modules.erp.accounting.journal import Journal
from eke_ops.modules.erp.core import ErpValidationError
from eke_ops.modules.erp.core.numbers import ZERO
from eke_ops.modules.erp.masters.item import Item

from ..document_context import DocumentContext
from ..transaction_document import TransactionDocument
from .item_doctype import ItemDocType


class InvoiceDocType(ItemDocType):
    """A sales or purchase invoice: books the party balance, revenue or cost, and tax."""

    tracks = "billed_qty"
    dated_status = True

    def validate(self, document: TransactionDocument, context: DocumentContext) -> None:
        super().validate(document, context)
        document.due_date = document.due_date or document.posting_date
        if document.due_date < document.posting_date:
            raise ErpValidationError("the due date is before the posting date")

    @abstractmethod
    def line_account(self, item: Item, context: DocumentContext) -> str: ...

    def on_submit(self, document: TransactionDocument, context: DocumentContext) -> None:
        super().on_submit(document, context)
        sign = self.side.party_sign
        journal = Journal()
        journal.debit(
            context.accounts[self.side.party_account],
            document.grand_total * sign,
            party=document.party,
            against=document.id,
        )
        for line in document.lines:
            account = self.line_account(context.masters.item(line.item_id), context)
            journal.credit(account, line.amount * sign)
        journal.credit(context.accounts[self.side.tax_account], document.tax_total * sign)
        if entries := journal.entries():
            context.ledger.post(document.voucher, entries)
        document.outstanding_amount = document.grand_total

    def on_cancel(self, document: TransactionDocument, context: DocumentContext) -> None:
        super().on_cancel(document, context)
        context.ledger.reverse(document.voucher)
        document.outstanding_amount = ZERO

    def submitted_status(self, document: TransactionDocument, today: date) -> str:
        if document.outstanding_amount <= 0:
            return "Paid"
        if document.outstanding_amount < document.grand_total:
            return "Partly Paid"
        if document.due_date and document.due_date < today:
            return "Overdue"
        return "Unpaid"

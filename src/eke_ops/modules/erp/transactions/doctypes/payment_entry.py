from datetime import date

from eke_ops.modules.erp.accounting.journal import Journal
from eke_ops.modules.erp.core import ErpValidationError, money, new_id
from eke_ops.modules.erp.core.numbers import ZERO

from ..document_context import DocumentContext
from ..document_line import DocumentLine
from ..transaction_document import TransactionDocument
from .doctype import DocType
from .trade_side import BUYING, SELLING, TradeSide

SIDES = {side.payment_type: side for side in (SELLING, BUYING)}
CASH_ACCOUNT_TYPES = {"Bank", "Cash"}


class PaymentEntry(DocType):
    """Money received from a customer or paid to a supplier, allocated to invoices.

    Lines allocate part of the paid amount to invoices; the rest stays on the
    party account as an advance.
    """

    slug = "payment-entry"
    title = "Payment Entry"
    prefix = "PAY"
    area = "accounts"
    sources = ("sales-invoice", "purchase-invoice")

    @staticmethod
    def side(document: TransactionDocument) -> TradeSide:
        try:
            return SIDES[document.payment_type or ""]
        except KeyError:
            raise ErpValidationError("payment type must be Receive or Pay") from None

    def validate_party(self, document: TransactionDocument, context: DocumentContext) -> None:
        side = self.side(document)
        document.party_type = side.party_type
        context.party(side.party_type, document.party_id)

    def validate_lines(self, document: TransactionDocument, context: DocumentContext) -> None:
        side = self.side(document)
        document.paid_amount = money(document.paid_amount)
        if document.paid_amount <= 0:
            raise ErpValidationError("the paid amount must be positive")
        document.account_id = document.account_id or context.accounts["bank"]
        if context.account(document.account_id).account_type not in CASH_ACCOUNT_TYPES:
            raise ErpValidationError("payments must use a bank or cash account")
        for idx, line in enumerate(document.lines, start=1):
            line.idx = idx
            line.item_id, line.qty, line.rate = None, ZERO, ZERO
            line.amount = money(line.amount)
            if line.amount <= 0:
                raise ErpValidationError(f"row {idx}: the allocated amount must be positive")
            invoice = context.linked(line.source_document_id, (side.invoice_doctype,))
            if invoice.party_id != document.party_id:
                raise ErpValidationError(f"row {idx}: {invoice.name} has another party")
            if line.amount > invoice.outstanding_amount:
                raise ErpValidationError(
                    f"row {idx}: {invoice.name} has only {invoice.outstanding_amount} outstanding"
                )
        if self.allocated(document) > document.paid_amount:
            raise ErpValidationError("the allocated amount exceeds the paid amount")

    @staticmethod
    def allocated(document: TransactionDocument):
        return sum((line.amount for line in document.lines), ZERO)

    def compute_totals(self, document: TransactionDocument) -> None:
        document.tax_rate = document.tax_total = ZERO
        document.net_total = document.grand_total = document.paid_amount
        document.outstanding_amount = document.paid_amount - self.allocated(document)

    def on_submit(self, document: TransactionDocument, context: DocumentContext) -> None:
        side = self.side(document)
        sign = side.party_sign
        party_account = context.accounts[side.party_account]
        journal = Journal().debit(document.account_id, document.paid_amount * sign)
        for line in document.lines:
            invoice = context.linked(line.source_document_id, (side.invoice_doctype,))
            if line.amount > invoice.outstanding_amount:
                raise ErpValidationError(f"{invoice.name} has changed; reload the payment")
            invoice.outstanding_amount -= line.amount
            context.touch(invoice)
            journal.credit(party_account, line.amount * sign, document.party, invoice.id)
        journal.credit(party_account, document.outstanding_amount * sign, document.party)
        context.ledger.post(document.voucher, journal.entries())

    def on_cancel(self, document: TransactionDocument, context: DocumentContext) -> None:
        side = self.side(document)
        for line in document.lines:
            invoice = context.linked(line.source_document_id, (side.invoice_doctype,))
            invoice.outstanding_amount += line.amount
            context.touch(invoice)
        context.ledger.reverse(document.voucher)

    def map_from(
        self, source: TransactionDocument, document_id: str, today: date
    ) -> TransactionDocument:
        if source.doctype not in self.sources:
            return super().map_from(source, document_id, today)
        if source.outstanding_amount <= 0:
            raise ErpValidationError(f"{source.name} is already paid")
        side = next(side for side in SIDES.values() if side.invoice_doctype == source.doctype)
        return TransactionDocument(
            id=document_id,
            organization_id=source.organization_id,
            company_id=source.company_id,
            doctype=self.slug,
            posting_date=today,
            party_id=source.party_id,
            payment_type=side.payment_type,
            paid_amount=source.outstanding_amount,
            lines=[
                DocumentLine(
                    id=new_id("line"),
                    idx=1,
                    source_document_id=source.id,
                    amount=source.outstanding_amount,
                )
            ],
        )

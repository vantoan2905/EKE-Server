from abc import ABC, abstractmethod
from datetime import date
from typing import ClassVar

from eke_ops.modules.erp.core import DocStatus, ErpValidationError

from ..document_context import DocumentContext
from ..transaction_document import TransactionDocument


class DocType(ABC):
    """Behavior of one kind of ERP document, as a template method.

    `validate` runs on every save and again at submit. `on_submit` and
    `on_cancel` post to and reverse the ledgers; cancelling must undo exactly
    what submitting did.
    """

    slug: ClassVar[str]
    title: ClassVar[str]
    prefix: ClassVar[str]
    area: ClassVar[str]
    party_type: ClassVar[str | None] = None
    sources: ClassVar[tuple[str, ...]] = ()
    # True when the submitted status depends on today's date and header fields only.
    dated_status: ClassVar[bool] = False

    def naming_prefix(self, document: TransactionDocument) -> str:
        return f"{self.prefix}-{document.posting_date.year}-"

    def validate(self, document: TransactionDocument, context: DocumentContext) -> None:
        self.validate_party(document, context)
        self.validate_lines(document, context)
        self.compute_totals(document)

    def validate_party(self, document: TransactionDocument, context: DocumentContext) -> None:
        document.party_type = self.party_type
        if self.party_type is None:
            document.party_id = None
        else:
            context.party(self.party_type, document.party_id)

    @abstractmethod
    def validate_lines(self, document: TransactionDocument, context: DocumentContext) -> None: ...

    def compute_totals(self, document: TransactionDocument) -> None:
        """Set the document totals from its lines."""
        return None

    def on_submit(self, document: TransactionDocument, context: DocumentContext) -> None:
        """Post ledger entries and update linked documents."""
        return None

    def on_cancel(self, document: TransactionDocument, context: DocumentContext) -> None:
        """Reverse what `on_submit` did."""
        return None

    def status(self, document: TransactionDocument, today: date) -> str:
        if document.docstatus == DocStatus.DRAFT:
            return "Draft"
        if document.docstatus == DocStatus.CANCELLED:
            return "Cancelled"
        return self.submitted_status(document, today)

    def submitted_status(self, document: TransactionDocument, today: date) -> str:
        return "Submitted"

    def map_from(
        self, source: TransactionDocument, document_id: str, today: date
    ) -> TransactionDocument:
        """Build a draft of this doctype from what is still open on `source`."""
        raise ErpValidationError(f"a {self.title} cannot be made from {source.doctype}")

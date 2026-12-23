from collections.abc import Callable
from dataclasses import replace
from datetime import date

from eke_ops.modules.erp.core import (
    DocStatus,
    ErpAccess,
    ErpNotFound,
    ErpStateError,
    ErpValidationError,
    new_id,
)
from eke_ops.modules.erp.core.numbers import ZERO
from eke_ops.modules.erp.erp_unit_of_work import ErpUnitOfWork
from eke_ops.modules.identity.policy import Principal

from .doctypes import DocType, DocTypeRegistry
from .document_context import DocumentContext
from .document_line import DocumentLine
from .dto import ErpDocumentInput
from .transaction_document import TransactionDocument

RESOURCE = "erp_document"


class TransactionService:
    """The document lifecycle for every doctype: save drafts, submit, cancel, amend, make.

    Permissions follow the doctype's area (`selling`, `buying`, `stock`,
    `accounts`): `read` to view, `write` to edit drafts, `submit` to submit and
    cancel. Documents of other organizations are reported as not found.
    """

    def __init__(
        self,
        unit_of_work: Callable[[], ErpUnitOfWork],
        registry: DocTypeRegistry,
        access: ErpAccess,
        clock: Callable[[], date] = date.today,
    ) -> None:
        self.unit_of_work = unit_of_work
        self.registry = registry
        self.access = access
        self.clock = clock

    def _doctype(self, principal: Principal, slug: str, level: str) -> DocType:
        doctype = self.registry[slug]
        self.access.require(principal, f"{doctype.area}:{level}", RESOURCE)
        return doctype

    def _load(
        self, uow: ErpUnitOfWork, principal: Principal, doctype: DocType, document_id: str
    ) -> TransactionDocument:
        document = uow.documents.get(principal.organization_id, document_id, for_update=True)
        if document is None or document.doctype != doctype.slug:
            raise ErpNotFound(f"{doctype.title} not found")
        return document

    def _context(self, uow: ErpUnitOfWork, principal: Principal, company_id: str):
        company = uow.companies.get(principal.organization_id, company_id)
        if company is None:
            raise ErpValidationError("unknown company")
        return uow.context(company, self.clock())

    def _save_touched(self, uow: ErpUnitOfWork, context: DocumentContext) -> None:
        """Persist linked documents whose quantities or balances changed."""
        for linked in context.touched.values():
            linked.status = self.registry[linked.doctype].status(linked, context.today)
            uow.documents.save(linked)

    @staticmethod
    def _apply(document: TransactionDocument, body: ErpDocumentInput, today: date) -> None:
        document.party_id = body.party_id
        document.posting_date = body.posting_date or document.posting_date or today
        document.due_date = body.due_date
        document.tax_rate = body.tax_rate
        document.payment_type = body.payment_type
        document.paid_amount = body.paid_amount
        document.account_id = body.account_id
        document.stock_entry_type = body.stock_entry_type
        document.remarks = body.remarks
        document.lines = [
            DocumentLine(id=new_id("line"), idx=idx, **line.model_dump())
            for idx, line in enumerate(body.lines, start=1)
        ]

    def get(self, principal: Principal, slug: str, document_id: str) -> TransactionDocument:
        doctype = self._doctype(principal, slug, "read")
        with self.unit_of_work() as uow:
            return self._current(doctype, self._load(uow, principal, doctype, document_id))

    def _current(self, doctype: DocType, document: TransactionDocument) -> TransactionDocument:
        """Refresh statuses such as `Overdue` that change with the date, not with writes."""
        if doctype.dated_status:
            document.status = doctype.status(document, self.clock())
        return document

    def create(
        self, principal: Principal, slug: str, body: ErpDocumentInput
    ) -> TransactionDocument:
        doctype = self._doctype(principal, slug, "write")
        today = self.clock()
        with self.unit_of_work() as uow:
            context = self._context(uow, principal, body.company_id)
            document = TransactionDocument(
                id=new_id("doc"),
                organization_id=principal.organization_id,
                company_id=context.company.id,
                doctype=doctype.slug,
                posting_date=body.posting_date or today,
                created_by_user_id=principal.user_id,
            )
            self._apply(document, body, today)
            self._insert(uow, doctype, document, context)
        self.access.record(principal, f"{doctype.area}:write", RESOURCE, document.id, "created")
        return document

    def _insert(
        self,
        uow: ErpUnitOfWork,
        doctype: DocType,
        document: TransactionDocument,
        context: DocumentContext,
    ) -> None:
        doctype.validate(document, context)
        document.name = document.name or uow.naming.next(
            document.organization_id, doctype.naming_prefix(document)
        )
        document.status = doctype.status(document, context.today)
        uow.documents.add(document)

    def update(
        self, principal: Principal, slug: str, document_id: str, body: ErpDocumentInput
    ) -> TransactionDocument:
        doctype = self._doctype(principal, slug, "write")
        with self.unit_of_work() as uow:
            document = self._load(uow, principal, doctype, document_id)
            self._require_status(document, DocStatus.DRAFT, "only drafts can be edited")
            if body.company_id != document.company_id:
                raise ErpValidationError("the company of a document cannot change")
            context = self._context(uow, principal, document.company_id)
            self._apply(document, body, context.today)
            doctype.validate(document, context)
            uow.documents.save(document)
        self.access.record(principal, f"{doctype.area}:write", RESOURCE, document_id, "updated")
        return document

    def delete(self, principal: Principal, slug: str, document_id: str) -> None:
        doctype = self._doctype(principal, slug, "write")
        with self.unit_of_work() as uow:
            document = self._load(uow, principal, doctype, document_id)
            self._require_status(document, DocStatus.DRAFT, "only drafts can be deleted")
            uow.documents.delete(document_id)
        self.access.record(principal, f"{doctype.area}:write", RESOURCE, document_id, "deleted")

    def submit(self, principal: Principal, slug: str, document_id: str) -> TransactionDocument:
        doctype = self._doctype(principal, slug, "submit")
        with self.unit_of_work() as uow:
            document = self._load(uow, principal, doctype, document_id)
            self._require_status(document, DocStatus.DRAFT, "the document is already submitted")
            context = self._context(uow, principal, document.company_id)
            doctype.validate(document, context)
            doctype.on_submit(document, context)
            document.docstatus = DocStatus.SUBMITTED
            document.status = doctype.status(document, context.today)
            uow.documents.save(document)
            self._save_touched(uow, context)
        self.access.record(principal, f"{doctype.area}:submit", RESOURCE, document_id, "submitted")
        return document

    def cancel(self, principal: Principal, slug: str, document_id: str) -> TransactionDocument:
        doctype = self._doctype(principal, slug, "submit")
        with self.unit_of_work() as uow:
            document = self._load(uow, principal, doctype, document_id)
            self._require_status(document, DocStatus.SUBMITTED, "only submitted documents cancel")
            if linked := uow.documents.linked_submitted(document_id):
                raise ErpStateError(f"cancel the linked documents first: {', '.join(linked)}")
            context = self._context(uow, principal, document.company_id)
            doctype.on_cancel(document, context)
            document.docstatus = DocStatus.CANCELLED
            document.status = doctype.status(document, context.today)
            uow.documents.save(document)
            self._save_touched(uow, context)
        self.access.record(principal, f"{doctype.area}:submit", RESOURCE, document_id, "cancelled")
        return document

    def amend(self, principal: Principal, slug: str, document_id: str) -> TransactionDocument:
        """Copy a cancelled document into a new draft named `<name>-<n>`."""
        doctype = self._doctype(principal, slug, "write")
        with self.unit_of_work() as uow:
            original = self._load(uow, principal, doctype, document_id)
            self._require_status(original, DocStatus.CANCELLED, "only cancelled documents amend")
            base, _, number = original.name.rpartition("-")
            name = f"{base}-{int(number) + 1}" if original.amended_from else f"{original.name}-1"
            document = replace(
                original,
                id=new_id("doc"),
                name=name,
                docstatus=DocStatus.DRAFT,
                amended_from=original.id,
                outstanding_amount=ZERO,
                created_by_user_id=principal.user_id,
                created_at=None,
                modified_at=None,
                lines=[
                    replace(line, id=new_id("line"), fulfilled_qty=ZERO, billed_qty=ZERO)
                    for line in original.lines
                ],
            )
            self._insert(uow, doctype, document, self._context(uow, principal, original.company_id))
        self.access.record(principal, f"{doctype.area}:write", RESOURCE, document.id, "amended")
        return document

    def make(
        self, principal: Principal, source_slug: str, source_id: str, target_slug: str
    ) -> TransactionDocument:
        """Create a draft of `target_slug` for what is still open on a submitted source."""
        source_type = self._doctype(principal, source_slug, "read")
        target = self._doctype(principal, target_slug, "write")
        with self.unit_of_work() as uow:
            source = self._load(uow, principal, source_type, source_id)
            self._require_status(source, DocStatus.SUBMITTED, "submit the source document first")
            context = self._context(uow, principal, source.company_id)
            document = target.map_from(source, new_id("doc"), context.today)
            document.created_by_user_id = principal.user_id
            self._insert(uow, target, document, context)
        self.access.record(principal, f"{target.area}:write", RESOURCE, document.id, "created")
        return document

    @staticmethod
    def _require_status(document: TransactionDocument, status: DocStatus, message: str) -> None:
        if document.docstatus != status:
            raise ErpStateError(message)

    def list(
        self,
        principal: Principal,
        slug: str,
        company_id: str | None = None,
        status: str | None = None,
        party_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[TransactionDocument]:
        doctype = self._doctype(principal, slug, "read")
        with self.unit_of_work() as uow:
            documents = uow.documents.list(
                principal.organization_id, doctype.slug, company_id, status, party_id, limit, offset
            )
        return [self._current(doctype, document) for document in documents]

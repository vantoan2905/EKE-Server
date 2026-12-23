from dataclasses import dataclass, field
from datetime import date

from eke_ops.modules.erp.accounting.ledger import Ledger
from eke_ops.modules.erp.core import DocStatus, ErpValidationError
from eke_ops.modules.erp.masters.item import Item
from eke_ops.modules.erp.masters.party import Party
from eke_ops.modules.erp.masters.warehouse import Warehouse
from eke_ops.modules.erp.setup.account import Account
from eke_ops.modules.erp.setup.account_book import AccountBook
from eke_ops.modules.erp.setup.company import Company
from eke_ops.modules.erp.stock.stock_book import StockBook

from .document_store import DocumentStore
from .master_directory import MasterDirectory
from .transaction_document import TransactionDocument


@dataclass
class DocumentContext:
    """What a doctype may use while validating, submitting or cancelling a document.

    Linked documents are loaded once, locked, and saved by the service when touched.
    """

    company: Company
    accounts: AccountBook
    masters: MasterDirectory
    documents: DocumentStore
    ledger: Ledger
    stock: StockBook
    today: date
    touched: dict[str, TransactionDocument] = field(default_factory=dict)
    _loaded: dict[str, TransactionDocument] = field(default_factory=dict)

    def item(self, item_id: str | None) -> Item:
        item = self.masters.item(item_id) if item_id else None
        if item is None:
            raise ErpValidationError(f"unknown item {item_id}")
        if item.disabled:
            raise ErpValidationError(f"item {item.code} is disabled")
        return item

    def party(self, party_type: str, party_id: str | None) -> Party:
        party = self.masters.party(party_id) if party_id else None
        if party is None or party.party_type != party_type:
            raise ErpValidationError(f"a {party_type.lower()} is required")
        if party.disabled:
            raise ErpValidationError(f"{party_type} {party.name} is disabled")
        return party

    def warehouse(self, warehouse_id: str | None) -> Warehouse:
        warehouse = self.masters.warehouse(warehouse_id) if warehouse_id else None
        if warehouse is None or warehouse.company_id != self.company.id:
            raise ErpValidationError(f"unknown warehouse {warehouse_id}")
        if warehouse.disabled:
            raise ErpValidationError(f"warehouse {warehouse.name} is disabled")
        return warehouse

    def account(self, account_id: str) -> Account:
        account = self.masters.account(account_id)
        if account is None or account.company_id != self.company.id:
            raise ErpValidationError(f"unknown account {account_id}")
        if account.is_group:
            raise ErpValidationError(f"{account.name} is a group account")
        return account

    def linked(self, document_id: str | None, doctypes: tuple[str, ...]) -> TransactionDocument:
        """Load a submitted document of this company that a line refers to."""
        document = self._loaded.get(document_id or "")
        if document is None and document_id:
            document = self.documents.get(
                self.company.organization_id, document_id, for_update=True
            )
        if (
            document is None
            or document.company_id != self.company.id
            or document.doctype not in doctypes
        ):
            raise ErpValidationError(f"linked document {document_id} not found")
        if document.docstatus != DocStatus.SUBMITTED:
            raise ErpValidationError(f"{document.name} is not submitted")
        self._loaded[document.id] = document
        return document

    def touch(self, document: TransactionDocument) -> None:
        self.touched[document.id] = document

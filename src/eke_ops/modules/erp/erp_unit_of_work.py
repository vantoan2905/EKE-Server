from datetime import date

from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .accounting.sql_ledger import SqlLedger
from .core import ErpValidationError, NamingSeries
from .masters.item_repository import ItemRepository
from .masters.party_repository import PartyRepository
from .masters.warehouse_repository import WarehouseRepository
from .setup.account_repository import AccountRepository
from .setup.company import Company
from .setup.company_repository import CompanyRepository
from .stock.sql_stock_book import SqlStockBook
from .transactions.document_context import DocumentContext
from .transactions.document_repository import DocumentRepository
from .transactions.sql_master_directory import SqlMasterDirectory


class ErpUnitOfWork:
    """One database transaction shared by every ERP repository and ledger.

    A document, its ledger entries and the linked documents it updates commit
    together or not at all.
    """

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def __enter__(self) -> "ErpUnitOfWork":
        self.session = Session(self.engine)
        self.session.begin()
        self.companies = CompanyRepository(self.session)
        self.accounts = AccountRepository(self.session)
        self.parties = PartyRepository(self.session)
        self.items = ItemRepository(self.session)
        self.warehouses = WarehouseRepository(self.session)
        self.documents = DocumentRepository(self.session)
        self.naming = NamingSeries(self.session)
        self.ledger = SqlLedger(self.session)
        self.stock = SqlStockBook(self.session)
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        try:
            if exc_type is None:
                self.session.commit()
            else:
                self.session.rollback()
        except IntegrityError as error:
            self.session.rollback()
            raise ErpValidationError("a record with the same name already exists") from error
        finally:
            self.session.close()
        if isinstance(exc, IntegrityError):
            raise ErpValidationError("a record with the same name already exists") from exc

    def context(self, company: Company, today: date) -> DocumentContext:
        masters = SqlMasterDirectory(
            company.organization_id, self.items, self.parties, self.warehouses, self.accounts
        )
        return DocumentContext(
            company=company,
            accounts=self.accounts.book(company.id),
            masters=masters,
            documents=self.documents,
            ledger=self.ledger,
            stock=self.stock,
            today=today,
        )

"""An in-memory ERP: the real doctypes and service over dictionary-backed stores."""

from copy import deepcopy
from datetime import date
from decimal import Decimal
from itertools import count

import pytest

from eke_ops.modules.erp.accounting import GlEntry
from eke_ops.modules.erp.core import ErpAccess, Voucher
from eke_ops.modules.erp.masters import Item, Party, Warehouse
from eke_ops.modules.erp.setup import Account, AccountBook, Company
from eke_ops.modules.erp.setup.chart_template import STANDARD_CHART
from eke_ops.modules.erp.stock import BinState, MovingAverage, StockChange, StockMove
from eke_ops.modules.erp.transactions.doctypes import DocTypeRegistry
from eke_ops.modules.erp.transactions.document_context import DocumentContext
from eke_ops.modules.erp.transactions.dto import ErpDocumentInput
from eke_ops.modules.erp.transactions.transaction_service import TransactionService
from eke_ops.modules.identity.policy import Principal

TODAY = date(2026, 3, 1)
ORG = "org"
ADMIN = Principal("admin", ORG, "Organization Admin", frozenset(), frozenset())
SALES = Principal("sales", ORG, "Sales Manager", frozenset(), frozenset())


class MemoryLedger:
    def __init__(self) -> None:
        self.rows: list[tuple[str, GlEntry, bool]] = []

    def post(self, voucher: Voucher, entries) -> None:
        self.rows.extend((voucher.id, entry, False) for entry in entries)

    def reverse(self, voucher: Voucher) -> None:
        mirrored = [
            (voucher.id, GlEntry(e.account_id, e.credit, e.debit, e.party_type, e.party_id), True)
            for voucher_id, e, cancelled in self.rows
            if voucher_id == voucher.id and not cancelled
        ]
        self.rows = [
            (v, e, True if v == voucher.id else cancelled) for v, e, cancelled in self.rows
        ]
        self.rows.extend(mirrored)

    def balance(self, account_id: str) -> Decimal:
        return sum(
            (e.debit - e.credit for _, e, _ in self.rows if e.account_id == account_id), Decimal(0)
        )

    def voucher(self, voucher_id: str) -> dict[str, Decimal]:
        totals: dict[str, Decimal] = {}
        for v, e, cancelled in self.rows:
            if v == voucher_id and not cancelled:
                totals[e.account_id] = totals.get(e.account_id, Decimal(0)) + e.debit - e.credit
        return totals


class MemoryStock:
    def __init__(self) -> None:
        self.bins: dict[tuple[str, str], BinState] = {}
        self.moves: list[tuple[str, str, str, Decimal, Decimal, bool]] = []
        self.valuation = MovingAverage()

    def move(self, voucher: Voucher, move: StockMove) -> StockChange:
        key = (move.item_id, move.warehouse_id)
        change = self.valuation.apply(
            self.bins.get(key, BinState()), move.qty, move.incoming_rate, move.incoming_value
        )
        self.bins[key] = change.state
        self.moves.append((voucher.id, *key, move.qty, change.value_difference, False))
        return change

    def reverse(self, voucher: Voucher) -> None:
        for row in [m for m in self.moves if m[0] == voucher.id and not m[5]][::-1]:
            _, item_id, warehouse_id, qty, difference, _ = row
            change = self.valuation.change(self.bins[(item_id, warehouse_id)], -qty, -difference)
            self.bins[(item_id, warehouse_id)] = change.state
        self.moves = [(*m[:5], True) if m[0] == voucher.id else m for m in self.moves]

    def balance(self, item_id: str, warehouse_id: str) -> BinState:
        return self.bins.get((item_id, warehouse_id), BinState())


class MemoryDocuments:
    """Stores copies, so a failed operation leaves stored documents unchanged."""

    def __init__(self) -> None:
        self.documents = {}

    def get(self, organization_id, document_id, for_update=False):
        document = self.documents.get(document_id)
        if document is None or document.organization_id != organization_id:
            return None
        return deepcopy(document)

    def add(self, document) -> None:
        self.documents[document.id] = deepcopy(document)

    save = add

    def delete(self, document_id) -> None:
        del self.documents[document_id]

    def list(self, organization_id, doctype, company_id, status, party_id, limit, offset):
        return [d for d in self.documents.values() if d.doctype == doctype][offset : offset + limit]

    def linked_submitted(self, document_id):
        return sorted(
            d.name
            for d in self.documents.values()
            if d.docstatus == 1 and any(line.source_document_id == document_id for line in d.lines)
        )


class MemoryMasters:
    def __init__(self, company: Company, accounts: list[Account]) -> None:
        self.company = company
        self.items: dict[str, Item] = {}
        self.parties: dict[str, Party] = {}
        self.warehouses: dict[str, Warehouse] = {}
        self.accounts = {account.id: account for account in accounts}

    def item(self, item_id):
        return self.items.get(item_id)

    def party(self, party_id):
        return self.parties.get(party_id)

    def warehouse(self, warehouse_id):
        return self.warehouses.get(warehouse_id)

    def account(self, account_id):
        return self.accounts.get(account_id)


class MemoryErp:
    """The world behind a `TransactionService`, with shortcuts for tests."""

    def __init__(self) -> None:
        company = Company("co", ORG, "Acme", "AC", default_warehouse_id="stores")
        # Account IDs are their roles, which keeps assertions readable.
        accounts = [
            Account(
                t.role or t.name,
                ORG,
                "co",
                t.name,
                t.root_type,
                None,
                t.account_type,
                t.is_group,
                t.role,
            )
            for t in STANDARD_CHART
        ]
        self.company = company
        self.masters = MemoryMasters(company, accounts)
        self.documents = MemoryDocuments()
        self.ledger = MemoryLedger()
        self.stock = MemoryStock()
        self.audit: list[tuple] = []
        self._numbers: dict[str, count] = {}
        self.masters.warehouses = {
            "stores": Warehouse("stores", ORG, "co", "Stores"),
            "shop": Warehouse("shop", ORG, "co", "Shop"),
        }
        self.masters.parties = {
            "cust": Party("cust", ORG, "Customer", "Contoso"),
            "supp": Party("supp", ORG, "Supplier", "Globex"),
        }
        self.masters.items = {
            "widget": Item(
                "widget", ORG, "WIDGET", "Widget", selling_rate=Decimal(50), buying_rate=Decimal(30)
            ),
            "service": Item(
                "service",
                ORG,
                "SERVICE",
                "Support",
                is_stock_item=False,
                selling_rate=Decimal(100),
                buying_rate=Decimal(80),
            ),
        }
        self.service = TransactionService(
            lambda: self, DocTypeRegistry.standard(), ErpAccess(self._record), lambda: TODAY
        )

    # The unit-of-work interface the service uses.
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    @property
    def companies(self):
        return self

    def get(self, organization_id, company_id):
        return self.company if (organization_id, company_id) == (ORG, "co") else None

    @property
    def naming(self):
        return self

    def next(self, organization_id, prefix):
        return f"{prefix}{next(self._numbers.setdefault(prefix, count(1))):05d}"

    def context(self, company, today):
        return DocumentContext(
            company=company,
            accounts=AccountBook.of(company.id, self.masters.accounts.values()),
            masters=self.masters,
            documents=self.documents,
            ledger=self.ledger,
            stock=self.stock,
            today=today,
        )

    def _record(self, *event):
        self.audit.append(event)

    # Shortcuts.
    def create(self, slug, principal=ADMIN, **fields):
        body = ErpDocumentInput(company_id="co", **fields)
        return self.service.create(principal, slug, body)

    def submit(self, slug, document, principal=ADMIN):
        return self.service.submit(principal, slug, document.id)

    def stored(self, document):
        return self.documents.documents[document.id]


@pytest.fixture
def erp() -> MemoryErp:
    return MemoryErp()

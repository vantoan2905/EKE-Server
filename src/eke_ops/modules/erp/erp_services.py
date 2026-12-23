from dataclasses import dataclass
from functools import partial

from sqlalchemy import Engine

from eke_ops.modules.identity.ports import AuditDecision

from .core import ErpAccess
from .erp_unit_of_work import ErpUnitOfWork
from .masters.item_service import ItemService
from .masters.party_service import PartyService
from .masters.warehouse_service import WarehouseService
from .reports.report_service import ReportService
from .setup.company_service import CompanyService
from .transactions.doctypes import DocTypeRegistry
from .transactions.transaction_service import TransactionService


@dataclass(frozen=True)
class ErpServices:
    companies: CompanyService
    customers: PartyService
    suppliers: PartyService
    items: ItemService
    warehouses: WarehouseService
    documents: TransactionService
    reports: ReportService

    @classmethod
    def create(cls, engine: Engine, audit: AuditDecision) -> "ErpServices":
        unit_of_work = partial(ErpUnitOfWork, engine)
        access = ErpAccess(audit)
        return cls(
            companies=CompanyService(unit_of_work, access),
            customers=PartyService(unit_of_work, access, "Customer"),
            suppliers=PartyService(unit_of_work, access, "Supplier"),
            items=ItemService(unit_of_work, access),
            warehouses=WarehouseService(unit_of_work, access),
            documents=TransactionService(unit_of_work, DocTypeRegistry.standard(), access),
            reports=ReportService(unit_of_work, access),
        )

from collections.abc import Callable
from dataclasses import replace

from eke_ops.modules.erp.core import ErpAccess, ErpNotFound, ErpValidationError, new_id
from eke_ops.modules.erp.erp_unit_of_work import ErpUnitOfWork
from eke_ops.modules.erp.masters.warehouse import Warehouse
from eke_ops.modules.identity.policy import Principal

from .account import Account
from .chart_template import STANDARD_CHART
from .company import Company
from .dto import CompanyInput, LedgerAccountInput

RESOURCE = "erp_company"


class CompanyService:
    """Companies with their standard chart of accounts and a default warehouse."""

    def __init__(self, unit_of_work: Callable[[], ErpUnitOfWork], access: ErpAccess) -> None:
        self.unit_of_work = unit_of_work
        self.access = access

    def get(self, principal: Principal, company_id: str) -> Company:
        self.access.require(principal, "erp:read", RESOURCE, company_id)
        with self.unit_of_work() as uow:
            return self._company(uow, principal, company_id)

    @staticmethod
    def _company(uow: ErpUnitOfWork, principal: Principal, company_id: str) -> Company:
        company = uow.companies.get(principal.organization_id, company_id)
        if company is None:
            raise ErpNotFound("company not found")
        return company

    def create(self, principal: Principal, body: CompanyInput) -> Company:
        self.access.require(principal, "erp:setup", RESOURCE)
        organization_id = principal.organization_id
        abbr = body.abbr.upper()
        with self.unit_of_work() as uow:
            company = uow.companies.add(
                Company(new_id("company"), organization_id, body.name, abbr, body.currency.upper())
            )
            ids: dict[str, str] = {}
            for template in STANDARD_CHART:
                account = uow.accounts.add(
                    Account(
                        id=new_id("account"),
                        organization_id=organization_id,
                        company_id=company.id,
                        name=f"{template.name} - {abbr}",
                        root_type=template.root_type,
                        parent_id=ids.get(template.parent or ""),
                        account_type=template.account_type,
                        is_group=template.is_group,
                        role=template.role,
                    )
                )
                ids[template.name] = account.id
            warehouse = uow.warehouses.save(
                Warehouse(new_id("warehouse"), organization_id, company.id, f"Stores - {abbr}")
            )
            uow.companies.set_default_warehouse(company.id, warehouse.id)
        self.access.record(principal, "erp:setup", RESOURCE, company.id, "created")
        return replace(company, default_warehouse_id=warehouse.id)

    def accounts(self, principal: Principal, company_id: str) -> list[Account]:
        self.access.require(principal, "erp:read", RESOURCE, company_id)
        with self.unit_of_work() as uow:
            self._company(uow, principal, company_id)
            return uow.accounts.list(company_id)

    def add_account(
        self, principal: Principal, company_id: str, body: LedgerAccountInput
    ) -> Account:
        self.access.require(principal, "erp:setup", RESOURCE, company_id)
        with self.unit_of_work() as uow:
            company = self._company(uow, principal, company_id)
            parent = uow.accounts.get(principal.organization_id, body.parent_id)
            if parent is None or parent.company_id != company_id or not parent.is_group:
                raise ErpValidationError("the parent must be a group account of this company")
            account = uow.accounts.add(
                Account(
                    id=new_id("account"),
                    organization_id=principal.organization_id,
                    company_id=company_id,
                    name=f"{body.name} - {company.abbr}",
                    root_type=parent.root_type,
                    parent_id=parent.id,
                    account_type=body.account_type,
                    is_group=body.is_group,
                )
            )
        self.access.record(principal, "erp:setup", "erp_account", account.id, "created")
        return account

    def list(self, principal: Principal) -> list[Company]:
        self.access.require(principal, "erp:read", RESOURCE)
        with self.unit_of_work() as uow:
            return uow.companies.list(principal.organization_id)

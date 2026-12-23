from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends

from eke_ops.api.dependencies import get_erp_services
from eke_ops.modules.erp.core import erp_http_errors
from eke_ops.modules.erp.erp_services import ErpServices
from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.users.controller import get_demo_principal

from .dto import (
    AgingRow,
    BalanceSheet,
    GlRow,
    ProfitAndLoss,
    StockBalanceRow,
    StockLedgerRow,
    TrialBalanceRow,
)

PrincipalDep = Annotated[Principal, Depends(get_demo_principal)]
ErpDep = Annotated[ErpServices, Depends(get_erp_services)]


class ReportController(APIRouter):
    """Periods default to the current year to date."""

    def __init__(self) -> None:
        super().__init__(prefix="/erp/reports", tags=["ERP reports"])
        for path, endpoint in (
            ("/trial-balance", self.trial_balance),
            ("/profit-and-loss", self.profit_and_loss),
            ("/balance-sheet", self.balance_sheet),
            ("/general-ledger", self.general_ledger),
            ("/accounts-receivable", self.receivables),
            ("/accounts-payable", self.payables),
            ("/stock-balance", self.stock_balance),
            ("/stock-ledger", self.stock_ledger),
        ):
            self.add_api_route(path, endpoint, methods=["GET"])

    def trial_balance(
        self,
        company_id: str,
        principal: PrincipalDep,
        erp: ErpDep,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> list[TrialBalanceRow]:
        with erp_http_errors():
            return erp.reports.trial_balance(principal, company_id, from_date, to_date)

    def profit_and_loss(
        self,
        company_id: str,
        principal: PrincipalDep,
        erp: ErpDep,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> ProfitAndLoss:
        with erp_http_errors():
            return erp.reports.profit_and_loss(principal, company_id, from_date, to_date)

    def balance_sheet(
        self, company_id: str, principal: PrincipalDep, erp: ErpDep, as_of: date | None = None
    ) -> BalanceSheet:
        with erp_http_errors():
            return erp.reports.balance_sheet(principal, company_id, as_of)

    def general_ledger(
        self,
        company_id: str,
        principal: PrincipalDep,
        erp: ErpDep,
        from_date: date | None = None,
        to_date: date | None = None,
        account_id: str | None = None,
        party_id: str | None = None,
        voucher_id: str | None = None,
        include_cancelled: bool = False,
    ) -> list[GlRow]:
        with erp_http_errors():
            return erp.reports.general_ledger(
                principal,
                company_id,
                from_date,
                to_date,
                account_id,
                party_id,
                voucher_id,
                include_cancelled,
            )

    def receivables(self, company_id: str, principal: PrincipalDep, erp: ErpDep) -> list[AgingRow]:
        """Open sales invoices by days overdue: 0-30, 31-60, 61-90 and 90+."""
        with erp_http_errors():
            return erp.reports.receivables(principal, company_id)

    def payables(self, company_id: str, principal: PrincipalDep, erp: ErpDep) -> list[AgingRow]:
        with erp_http_errors():
            return erp.reports.payables(principal, company_id)

    def stock_balance(
        self,
        company_id: str,
        principal: PrincipalDep,
        erp: ErpDep,
        warehouse_id: str | None = None,
    ) -> list[StockBalanceRow]:
        with erp_http_errors():
            return erp.reports.stock_balance(principal, company_id, warehouse_id)

    def stock_ledger(
        self,
        company_id: str,
        principal: PrincipalDep,
        erp: ErpDep,
        from_date: date | None = None,
        to_date: date | None = None,
        item_id: str | None = None,
        warehouse_id: str | None = None,
    ) -> list[StockLedgerRow]:
        with erp_http_errors():
            return erp.reports.stock_ledger(
                principal, company_id, from_date, to_date, item_id, warehouse_id
            )


router = ReportController()

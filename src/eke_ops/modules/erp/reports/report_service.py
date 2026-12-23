from collections.abc import Callable
from datetime import date

from sqlalchemy.orm import Session

from eke_ops.modules.erp.core import ErpAccess, ErpNotFound
from eke_ops.modules.erp.erp_unit_of_work import ErpUnitOfWork
from eke_ops.modules.identity.policy import Principal

from .accounting_reports import AccountingReports
from .dto import (
    AgingRow,
    BalanceSheet,
    GlRow,
    ProfitAndLoss,
    StockBalanceRow,
    StockLedgerRow,
    TrialBalanceRow,
)
from .stock_reports import StockReports

RESOURCE = "erp_report"


class ReportService:
    """Financial reports need `accounts:read`; stock reports need `stock:read`.

    Periods default to the current calendar year up to today.
    """

    def __init__(
        self,
        unit_of_work: Callable[[], ErpUnitOfWork],
        access: ErpAccess,
        clock: Callable[[], date] = date.today,
    ) -> None:
        self.unit_of_work = unit_of_work
        self.access = access
        self.clock = clock

    def _period(self, from_date: date | None, to_date: date | None) -> tuple[date, date]:
        today = self.clock()
        return from_date or today.replace(month=1, day=1), to_date or today

    def _read[R, T](
        self,
        principal: Principal,
        action: str,
        company_id: str,
        reports: Callable[[Session], R],
        read: Callable[[R], T],
    ) -> T:
        self.access.require(principal, action, RESOURCE, company_id)
        with self.unit_of_work() as uow:
            if uow.companies.get(principal.organization_id, company_id) is None:
                raise ErpNotFound("company not found")
            return read(reports(uow.session))

    def _accounting[T](
        self, principal: Principal, company_id: str, read: Callable[[AccountingReports], T]
    ) -> T:
        return self._read(principal, "accounts:read", company_id, AccountingReports, read)

    def _stock[T](
        self, principal: Principal, company_id: str, read: Callable[[StockReports], T]
    ) -> T:
        return self._read(principal, "stock:read", company_id, StockReports, read)

    def trial_balance(
        self, principal: Principal, company_id: str, from_date=None, to_date=None
    ) -> list[TrialBalanceRow]:
        start, end = self._period(from_date, to_date)
        return self._accounting(
            principal, company_id, lambda r: r.trial_balance(company_id, start, end)
        )

    def profit_and_loss(
        self, principal: Principal, company_id: str, from_date=None, to_date=None
    ) -> ProfitAndLoss:
        start, end = self._period(from_date, to_date)
        return self._accounting(
            principal, company_id, lambda r: r.profit_and_loss(company_id, start, end)
        )

    def balance_sheet(self, principal: Principal, company_id: str, as_of=None) -> BalanceSheet:
        as_of = as_of or self.clock()
        return self._accounting(principal, company_id, lambda r: r.balance_sheet(company_id, as_of))

    def general_ledger(
        self,
        principal: Principal,
        company_id: str,
        from_date=None,
        to_date=None,
        account_id: str | None = None,
        party_id: str | None = None,
        voucher_id: str | None = None,
        include_cancelled: bool = False,
    ) -> list[GlRow]:
        start, end = self._period(from_date, to_date)
        return self._accounting(
            principal,
            company_id,
            lambda r: r.general_ledger(
                company_id, start, end, account_id, party_id, voucher_id, include_cancelled
            ),
        )

    def receivables(self, principal: Principal, company_id: str) -> list[AgingRow]:
        today = self.clock()
        return self._accounting(
            principal, company_id, lambda r: r.aging(company_id, "sales-invoice", today)
        )

    def payables(self, principal: Principal, company_id: str) -> list[AgingRow]:
        today = self.clock()
        return self._accounting(
            principal, company_id, lambda r: r.aging(company_id, "purchase-invoice", today)
        )

    def stock_balance(
        self, principal: Principal, company_id: str, warehouse_id: str | None = None
    ) -> list[StockBalanceRow]:
        return self._stock(
            principal, company_id, lambda r: r.stock_balance(company_id, warehouse_id)
        )

    def stock_ledger(
        self,
        principal: Principal,
        company_id: str,
        from_date=None,
        to_date=None,
        item_id: str | None = None,
        warehouse_id: str | None = None,
    ) -> list[StockLedgerRow]:
        start, end = self._period(from_date, to_date)
        return self._stock(
            principal,
            company_id,
            lambda r: r.stock_ledger(company_id, start, end, item_id, warehouse_id),
        )

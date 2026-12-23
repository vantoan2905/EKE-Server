from datetime import date

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models import ErpAccount, ErpDocument, ErpGlEntry, ErpParty
from eke_ops.modules.erp.core import DocStatus
from eke_ops.modules.erp.core.numbers import ZERO

from .dto import (
    AgingRow,
    BalanceSheet,
    GlRow,
    ProfitAndLoss,
    StatementLine,
    TrialBalanceRow,
)

BUCKETS = ((30, "0-30"), (60, "31-60"), (90, "61-90"))


class AccountingReports:
    """Read models over the general ledger. Cancelled vouchers net to zero and are skipped."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def _balances(self, company_id: str, from_date: date, to_date: date) -> Select:
        """Per account: net balance before `from_date`, then debits and credits until `to_date`."""
        before = ErpGlEntry.posting_date < from_date
        during = ErpGlEntry.posting_date >= from_date
        return (
            select(
                ErpAccount.id,
                ErpAccount.name,
                ErpAccount.root_type,
                func.coalesce(func.sum(ErpGlEntry.debit - ErpGlEntry.credit).filter(before), 0),
                func.coalesce(func.sum(ErpGlEntry.debit).filter(during), 0),
                func.coalesce(func.sum(ErpGlEntry.credit).filter(during), 0),
            )
            .join(ErpAccount, ErpAccount.id == ErpGlEntry.account_id)
            .where(
                ErpGlEntry.company_id == company_id,
                ErpGlEntry.is_cancelled.is_(False),
                ErpGlEntry.posting_date <= to_date,
            )
            .group_by(ErpAccount.id, ErpAccount.name, ErpAccount.root_type)
            .order_by(ErpAccount.root_type, ErpAccount.name)
        )

    def trial_balance(
        self, company_id: str, from_date: date, to_date: date
    ) -> list[TrialBalanceRow]:
        return [
            TrialBalanceRow(
                account_id=account_id,
                account=name,
                root_type=root_type,
                opening=opening,
                debit=debit,
                credit=credit,
                closing=opening + debit - credit,
            )
            for account_id, name, root_type, opening, debit, credit in self.session.execute(
                self._balances(company_id, from_date, to_date)
            )
        ]

    def profit_and_loss(self, company_id: str, from_date: date, to_date: date) -> ProfitAndLoss:
        lines = [
            StatementLine(
                account_id=row.account_id,
                account=row.account,
                root_type=row.root_type,
                amount=(row.credit - row.debit)
                if row.root_type == "Income"
                else row.debit - row.credit,
            )
            for row in self.trial_balance(company_id, from_date, to_date)
            if row.root_type in {"Income", "Expense"}
        ]
        income = sum((line.amount for line in lines if line.root_type == "Income"), ZERO)
        expense = sum((line.amount for line in lines if line.root_type == "Expense"), ZERO)
        return ProfitAndLoss(
            from_date=from_date,
            to_date=to_date,
            income=income,
            expense=expense,
            net_profit=income - expense,
            lines=lines,
        )

    def balance_sheet(self, company_id: str, as_of: date) -> BalanceSheet:
        totals = {name: ZERO for name in ("Asset", "Liability", "Equity", "Income", "Expense")}
        lines = []
        for account_id, name, root_type, _, debit, credit in self.session.execute(
            self._balances(company_id, date.min, as_of)
        ):
            balance = debit - credit if root_type in {"Asset", "Expense"} else credit - debit
            totals[root_type] += balance
            if root_type in {"Asset", "Liability", "Equity"}:
                lines.append(
                    StatementLine(
                        account_id=account_id, account=name, root_type=root_type, amount=balance
                    )
                )
        return BalanceSheet(
            as_of=as_of,
            assets=totals["Asset"],
            liabilities=totals["Liability"],
            equity=totals["Equity"],
            unclosed_profit=totals["Income"] - totals["Expense"],
            lines=lines,
        )

    def general_ledger(
        self,
        company_id: str,
        from_date: date,
        to_date: date,
        account_id: str | None = None,
        party_id: str | None = None,
        voucher_id: str | None = None,
        include_cancelled: bool = False,
        limit: int = 500,
    ) -> list[GlRow]:
        statement = (
            select(ErpGlEntry, ErpAccount.name, ErpDocument.name)
            .join(ErpAccount, ErpAccount.id == ErpGlEntry.account_id)
            .join(ErpDocument, ErpDocument.id == ErpGlEntry.voucher_id)
            .where(
                ErpGlEntry.company_id == company_id,
                ErpGlEntry.posting_date.between(from_date, to_date),
            )
        )
        for column, value in (
            (ErpGlEntry.account_id, account_id),
            (ErpGlEntry.party_id, party_id),
            (ErpGlEntry.voucher_id, voucher_id),
        ):
            if value:
                statement = statement.where(column == value)
        if not include_cancelled:
            statement = statement.where(ErpGlEntry.is_cancelled.is_(False))
        rows = self.session.execute(
            statement.order_by(ErpGlEntry.posting_date, ErpGlEntry.id).limit(limit)
        )
        return [
            GlRow(
                id=entry.id,
                posting_date=entry.posting_date,
                account_id=entry.account_id,
                account=account,
                debit=entry.debit,
                credit=entry.credit,
                party_type=entry.party_type,
                party_id=entry.party_id,
                voucher_type=entry.voucher_type,
                voucher_id=entry.voucher_id,
                voucher_name=voucher,
                against_voucher_id=entry.against_voucher_id,
                is_cancelled=entry.is_cancelled,
            )
            for entry, account, voucher in rows
        ]

    def aging(self, company_id: str, doctype: str, today: date) -> list[AgingRow]:
        """Open invoices by days past their due date: receivables or payables."""
        rows = self.session.execute(
            select(ErpDocument, ErpParty.name)
            .join(ErpParty, ErpParty.id == ErpDocument.party_id)
            .where(
                ErpDocument.company_id == company_id,
                ErpDocument.doctype == doctype,
                ErpDocument.docstatus == int(DocStatus.SUBMITTED),
                ErpDocument.outstanding_amount > 0,
            )
            .order_by(ErpDocument.due_date, ErpDocument.name)
        )
        return [self._aging_row(document, party, today) for document, party in rows]

    @staticmethod
    def _aging_row(document: ErpDocument, party: str, today: date) -> AgingRow:
        due = document.due_date or document.posting_date
        days = max((today - due).days, 0)
        bucket = next((label for limit, label in BUCKETS if days <= limit), "90+")
        return AgingRow(
            document_id=document.id,
            name=document.name,
            party_id=document.party_id,
            party=party,
            posting_date=document.posting_date,
            due_date=due,
            grand_total=document.grand_total,
            outstanding_amount=document.outstanding_amount,
            days_overdue=days,
            bucket=bucket,
        )

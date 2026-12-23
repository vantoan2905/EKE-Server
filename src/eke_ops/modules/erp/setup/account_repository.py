from sqlalchemy import select
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models import ErpAccount

from .account import Account
from .account_book import AccountBook


def to_account(row: ErpAccount) -> Account:
    return Account(
        id=row.id,
        organization_id=row.organization_id,
        company_id=row.company_id,
        name=row.name,
        root_type=row.root_type,
        parent_id=row.parent_id,
        account_type=row.account_type,
        is_group=row.is_group,
        role=row.role,
    )


class AccountRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, organization_id: str, account_id: str) -> Account | None:
        row = self.session.get(ErpAccount, account_id)
        return to_account(row) if row and row.organization_id == organization_id else None

    def add(self, account: Account) -> Account:
        self.session.add(
            ErpAccount(
                id=account.id,
                organization_id=account.organization_id,
                company_id=account.company_id,
                name=account.name,
                parent_id=account.parent_id,
                root_type=account.root_type,
                account_type=account.account_type,
                is_group=account.is_group,
                role=account.role,
            )
        )
        self.session.flush()
        return account

    def book(self, company_id: str) -> AccountBook:
        return AccountBook.of(company_id, self.list(company_id))

    def list(self, company_id: str) -> list[Account]:
        rows = self.session.scalars(
            select(ErpAccount).where(ErpAccount.company_id == company_id).order_by(ErpAccount.name)
        )
        return [to_account(row) for row in rows]

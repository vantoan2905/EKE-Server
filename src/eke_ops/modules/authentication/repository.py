"""Database operations for authentication."""

from dataclasses import asdict
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models import (
    Account,
    AccountSession,
    PasswordResetToken,
)
from eke_ops.modules.authentication.ports import (
    DuplicateAccountError,
    NewAccount,
    StoredAccount,
)
from eke_ops.modules.identity.dto import AuthenticatedAccount


class AccountRepository:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def create_account(self, account: NewAccount) -> None:
        try:
            with Session(self.engine) as session, session.begin():
                session.add(Account(**asdict(account)))
        except IntegrityError as exc:
            raise DuplicateAccountError() from exc

    def get_account(self, email: str) -> StoredAccount | None:
        with Session(self.engine) as session:
            account = session.scalar(select(Account).where(Account.email == email))
            if account is None:
                return None
            return StoredAccount(
                account.id, account.email, account.display_name, account.password_hash
            )

    def create_session(self, token_hash: str, account_id: str, expires_at: datetime) -> None:
        with Session(self.engine) as session, session.begin():
            session.add(
                AccountSession(token_hash=token_hash, account_id=account_id, expires_at=expires_at)
            )

    def remove_session(self, token_hash: str) -> None:
        with Session(self.engine) as session, session.begin():
            session.execute(delete(AccountSession).where(AccountSession.token_hash == token_hash))

    def issue_reset(self, email: str, token_hash: str) -> bool:
        with Session(self.engine) as session, session.begin():
            account_id = session.scalar(select(Account.id).where(Account.email == email))
            if not account_id:
                return False
            statement = insert(PasswordResetToken).values(
                token_hash=token_hash,
                account_id=account_id,
                expires_at=func.now() + timedelta(minutes=15),
            )
            session.execute(
                statement.on_conflict_do_update(
                    index_elements=[PasswordResetToken.account_id],
                    set_={
                        "token_hash": statement.excluded.token_hash,
                        "expires_at": statement.excluded.expires_at,
                    },
                )
            )
            return True

    def consume_reset(self, token_hash: str, encoded: str) -> bool:
        with Session(self.engine) as session, session.begin():
            account_id = session.scalar(
                delete(PasswordResetToken)
                .where(
                    PasswordResetToken.token_hash == token_hash,
                    PasswordResetToken.expires_at > func.now(),
                )
                .returning(PasswordResetToken.account_id)
            )
            if account_id is None:
                return False
            session.execute(
                update(Account).where(Account.id == account_id).values(password_hash=encoded)
            )
            session.execute(delete(AccountSession).where(AccountSession.account_id == account_id))
            return True

    def find_session(self, token_hash: str, account_id: str) -> AuthenticatedAccount | None:
        with Session(self.engine) as session:
            row = (
                session.execute(
                    select(Account.id, Account.email, Account.display_name, Account.user_id)
                    .join(AccountSession, AccountSession.account_id == Account.id)
                    .where(
                        AccountSession.token_hash == token_hash,
                        AccountSession.account_id == account_id,
                        AccountSession.expires_at > func.now(),
                    )
                )
                .mappings()
                .one_or_none()
            )
            return AuthenticatedAccount.from_row(row) if row else None

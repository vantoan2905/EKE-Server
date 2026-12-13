"""Database operations for authentication."""
from datetime import datetime, timedelta
from dataclasses import asdict, dataclass

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from eke_ops.infrastructure.database.models import Account, AccountSession, PasswordResetToken
from eke_ops.infrastructure.database.session import engine


@dataclass(frozen=True)
class NewAccount:
    id: str
    email: str
    display_name: str
    password_hash: str


@dataclass(frozen=True)
class StoredAccount:
    id: str
    email: str
    display_name: str
    password_hash: str


class DuplicateAccountError(Exception):
    """An account violates a database uniqueness constraint."""


def create_account(account: NewAccount) -> None:
    try:
        with Session(engine) as session, session.begin():
            session.add(Account(**asdict(account)))
    except IntegrityError as exc:
        raise DuplicateAccountError() from exc


def get_account(email: str) -> StoredAccount | None:
    with Session(engine) as session:
        account = session.scalar(select(Account).where(Account.email == email))
        if account is None:
            return None
        return StoredAccount(account.id, account.email, account.display_name, account.password_hash)


def create_session(token_hash: str, account_id: str, expires_at: datetime) -> None:
    with Session(engine) as session, session.begin():
        session.add(AccountSession(token_hash=token_hash, account_id=account_id, expires_at=expires_at))


def remove_session(token_hash: str) -> None:
    with Session(engine) as session, session.begin():
        session.execute(delete(AccountSession).where(AccountSession.token_hash == token_hash))


def issue_reset(email: str, token_hash: str) -> bool:
    with Session(engine) as session, session.begin():
        account_id = session.scalar(select(Account.id).where(Account.email == email))
        if not account_id:
            return False
        statement = insert(PasswordResetToken).values(
            token_hash=token_hash, account_id=account_id, expires_at=func.now() + timedelta(minutes=15),
        )
        session.execute(statement.on_conflict_do_update(
            index_elements=[PasswordResetToken.account_id],
            set_={"token_hash": statement.excluded.token_hash, "expires_at": statement.excluded.expires_at},
        ))
        return True


def consume_reset(token_hash: str, encoded: str) -> bool:
    with Session(engine) as session, session.begin():
        account_id = session.scalar(delete(PasswordResetToken).where(
            PasswordResetToken.token_hash == token_hash, PasswordResetToken.expires_at > func.now()
        ).returning(PasswordResetToken.account_id))
        if account_id is None:
            return False
        session.execute(update(Account).where(Account.id == account_id).values(password_hash=encoded))
        session.execute(delete(AccountSession).where(AccountSession.account_id == account_id))
        return True

"""Account persistence contract used by the authentication service."""
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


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


class AccountStore(Protocol):
    def create_account(self, account: NewAccount) -> None: ...
    def get_account(self, email: str) -> StoredAccount | None: ...
    def create_session(self, token_hash: str, account_id: str, expires_at: datetime) -> None: ...
    def remove_session(self, token_hash: str) -> None: ...
    def issue_reset(self, email: str, token_hash: str) -> bool: ...
    def consume_reset(self, token_hash: str, encoded: str) -> bool: ...

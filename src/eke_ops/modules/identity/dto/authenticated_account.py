from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AuthenticatedAccount:
    id: str
    email: str
    display_name: str
    user_id: str | None

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> "AuthenticatedAccount":
        return cls(
            id=row["id"],
            email=row["email"],
            display_name=row["display_name"],
            user_id=row["user_id"],
        )

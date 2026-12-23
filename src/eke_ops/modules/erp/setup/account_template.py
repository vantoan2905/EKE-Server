from dataclasses import dataclass


@dataclass(frozen=True)
class AccountTemplate:
    name: str
    parent: str | None
    root_type: str
    account_type: str = ""
    is_group: bool = False
    role: str | None = None

from dataclasses import dataclass, field


@dataclass(frozen=True)
class StoredAccount:
    id: str
    email: str
    display_name: str
    password_hash: str = field(repr=False)

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Party:
    """A customer or a supplier."""

    id: str
    organization_id: str
    party_type: str
    name: str
    party_group: str = ""
    tax_id: str = ""
    email: str = ""
    disabled: bool = False
    created_at: datetime | None = None

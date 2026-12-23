from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Company:
    id: str
    organization_id: str
    name: str
    abbr: str
    currency: str = "USD"
    default_warehouse_id: str | None = None
    created_at: datetime | None = None

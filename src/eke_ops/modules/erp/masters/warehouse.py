from dataclasses import dataclass


@dataclass(frozen=True)
class Warehouse:
    id: str
    organization_id: str
    company_id: str
    name: str
    disabled: bool = False

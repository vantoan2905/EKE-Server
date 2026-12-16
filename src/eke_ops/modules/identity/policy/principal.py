from dataclasses import dataclass


@dataclass(frozen=True)
class Principal:
    user_id: str
    organization_id: str
    role: str
    departments: frozenset[str]
    projects: frozenset[str]

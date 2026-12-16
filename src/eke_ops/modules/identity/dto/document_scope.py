from dataclasses import dataclass


@dataclass(frozen=True)
class DocumentScope:
    organization_id: str
    workspace_organization_id: str
    classification: str = "internal"
    departments: tuple[str, ...] = ()
    projects: tuple[str, ...] = ()

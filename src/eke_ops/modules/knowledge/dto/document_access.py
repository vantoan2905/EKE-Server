from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class DocumentAccess:
    id: str
    title: str
    version: int
    classification: str
    organization_id: str
    workspace_organization_id: str
    departments: tuple[str, ...]
    projects: tuple[str, ...]
    restricted_access: bool = False
    granted_users: tuple[str, ...] = ()
    archived: bool = False

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> "DocumentAccess":
        return cls(
            id=row["id"],
            title=row["title"],
            version=row["version"],
            classification=row["classification"],
            organization_id=row["organization_id"],
            workspace_organization_id=row["workspace_organization_id"],
            departments=tuple(row["departments"] or ()),
            projects=tuple(row["projects"] or ()),
            restricted_access=bool(row.get("restricted_access", False)),
            granted_users=tuple(row.get("granted_users") or ()),
            archived=bool(row.get("archived", False)),
        )

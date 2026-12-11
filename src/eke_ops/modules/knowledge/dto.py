"""Typed data exchanged between document access and authorization layers."""
from dataclasses import dataclass
from typing import Any, Mapping
from pydantic import BaseModel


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

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> "DocumentAccess":
        return cls(
            id=row["id"], title=row["title"], version=row["version"],
            classification=row["classification"], organization_id=row["organization_id"],
            workspace_organization_id=row["workspace_organization_id"],
            departments=tuple(row["departments"] or ()), projects=tuple(row["projects"] or ()),
        )


class DocumentSummary(BaseModel):
    id: str
    title: str
    version: int
    classification: str


class DocumentChunk(BaseModel):
    id: str
    text: str


class DocumentResponse(DocumentSummary):
    chunks: list[DocumentChunk]

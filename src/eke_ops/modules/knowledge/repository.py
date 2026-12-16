"""ORM persistence for document metadata and chunks."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models import Document, DocumentChunkRow, Workspace
from eke_ops.modules.knowledge.dto import DocumentAccess


def document_access(document: Document, workspace_organization_id: str) -> DocumentAccess:
    return DocumentAccess(
        id=document.id,
        title=document.title,
        version=document.version,
        classification=document.classification,
        organization_id=document.organization_id,
        workspace_organization_id=workspace_organization_id,
        departments=tuple(document.departments or ()),
        projects=tuple(document.projects or ()),
    )


class DocumentRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_for_organization(self, organization_id: str) -> list[DocumentAccess]:
        rows = self.session.execute(
            select(Document, Workspace.organization_id)
            .join(Workspace, Workspace.id == Document.workspace_id)
            .where(Document.organization_id == organization_id)
            .order_by(Document.id)
        ).all()
        return [document_access(document, workspace_org) for document, workspace_org in rows]

    def get(self, document_id: str) -> DocumentAccess | None:
        row = self.session.execute(
            select(Document, Workspace.organization_id)
            .join(Workspace, Workspace.id == Document.workspace_id)
            .where(Document.id == document_id)
        ).first()
        return document_access(*row) if row else None

    def chunks(self, document_id: str) -> list[tuple[str, str]]:
        rows = self.session.execute(
            select(DocumentChunkRow.id, DocumentChunkRow.text)
            .where(DocumentChunkRow.document_id == document_id)
            .order_by(DocumentChunkRow.id)
        )
        return [(row.id, row.text) for row in rows]


@contextmanager
def open_repository(engine: Engine) -> Iterator[DocumentRepository]:
    """Keep metadata and chunk reads in one database session."""
    with Session(engine) as session:
        yield DocumentRepository(session)

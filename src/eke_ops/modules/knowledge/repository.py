"""ORM persistence for document metadata and chunks."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models import Document, DocumentChunkRow, User, Workspace
from eke_ops.infrastructure.database.models.document_access_grant import DocumentAccessGrant
from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.knowledge.dto import DocumentAccess
from eke_ops.modules.knowledge.dto.document_access_settings import DocumentAccessSettings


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
        restricted_access=document.restricted_access,
        granted_users=tuple(grant.user_id for grant in document.grants),
        archived=document.archived,
    )


class DocumentRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_for_organization(self, organization_id: str) -> list[DocumentAccess]:
        rows = self.session.execute(
            select(Document, Workspace.organization_id)
            .join(Workspace, Workspace.id == Document.workspace_id)
            .where(Document.organization_id == organization_id)
            .where(Document.archived.is_(False))
            .order_by(Document.id)
            .with_for_update(read=True, of=[Document, Workspace])
        ).all()
        return [document_access(document, workspace_org) for document, workspace_org in rows]

    def get(self, document_id: str, *, for_update: bool = False) -> DocumentAccess | None:
        row = self.session.execute(
            select(Document, Workspace.organization_id)
            .join(Workspace, Workspace.id == Document.workspace_id)
            .where(Document.id == document_id)
            .with_for_update(read=not for_update, of=[Document, Workspace])
        ).first()
        return document_access(*row) if row else None

    def principal(self, user_id: str) -> Principal | None:
        user = self.session.scalar(
            select(User).where(User.id == user_id).with_for_update(read=True)
        )
        if user is None:
            return None
        return Principal(
            user.id,
            user.organization_id,
            user.role,
            frozenset(user.departments),
            frozenset(user.projects),
        )

    def users_in_organization(self, organization_id: str, user_ids: set[str]) -> bool:
        found = self.session.scalars(
            select(User.id).where(User.organization_id == organization_id, User.id.in_(user_ids))
        ).all()
        return set(found) == user_ids

    def replace_access(self, document_id: str, settings: DocumentAccessSettings) -> None:
        document = self.session.get(Document, document_id)
        document.classification = settings.classification
        document.departments = sorted(set(settings.departments))
        document.projects = sorted(set(settings.projects))
        document.restricted_access = settings.restricted_access
        existing_grants = {grant.user_id: grant for grant in document.grants}
        document.grants = [
            existing_grants.get(user_id)
            or DocumentAccessGrant(user_id=user_id, document_id=document_id)
            for user_id in sorted(set(settings.granted_users))
        ]

    def chunks(self, document_id: str) -> list[tuple[str, str]]:
        document = self.session.get(Document, document_id)
        rows = self.session.execute(
            select(DocumentChunkRow.id, DocumentChunkRow.text)
            .where(DocumentChunkRow.document_id == document_id)
            .where(DocumentChunkRow.version_id == document.current_version_id)
            .order_by(DocumentChunkRow.id)
        )
        return [(row.id, row.text) for row in rows]


@contextmanager
def open_repository(engine: Engine) -> Iterator[DocumentRepository]:
    """Keep metadata and chunk reads in one database session."""
    with Session(engine) as session, session.begin():
        yield DocumentRepository(session)

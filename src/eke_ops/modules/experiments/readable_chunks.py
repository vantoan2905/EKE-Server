"""Independent access oracle used to detect retriever leaks."""

from sqlalchemy import and_, or_, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models import Document, DocumentChunkRow, Workspace
from eke_ops.modules.identity.policy import Principal, check_authorization
from eke_ops.modules.knowledge.repository import document_access


class ReadableChunks:
    """List the current-version chunks a principal may read, using only the policy.

    It deliberately shares no query code with the retrievers, so a filtering bug in
    a retriever shows up as an access violation instead of being repeated here.
    """

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def __call__(self, principal: Principal) -> frozenset[str]:
        with Session(self.engine) as session:
            rows = session.execute(
                select(Document, Workspace.organization_id)
                .join(Workspace, Workspace.id == Document.workspace_id)
                .where(Document.organization_id == principal.organization_id)
            ).all()
            readable = [
                document
                for document, workspace_org in rows
                if check_authorization(
                    principal, "document:read", document_access(document, workspace_org)
                )[0]
            ]
            if not readable:
                return frozenset()
            conditions = [
                and_(
                    DocumentChunkRow.document_id == document.id,
                    DocumentChunkRow.version_id == document.current_version_id
                    if document.current_version_id
                    else DocumentChunkRow.version_id.is_(None),
                )
                for document in readable
            ]
            return frozenset(session.scalars(select(DocumentChunkRow.id).where(or_(*conditions))))

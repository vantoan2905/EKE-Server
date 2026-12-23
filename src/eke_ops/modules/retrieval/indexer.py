"""Keep the vector index in step with published document versions."""

import logging

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models import Document, DocumentChunkRow, Workspace
from eke_ops.modules.knowledge.repository import document_access
from eke_ops.modules.retrieval.ports import Embedder, IndexedChunk, VectorIndex

logger = logging.getLogger(__name__)


class ChunkIndexer:
    """Project current chunk versions and their access metadata into a vector index.

    Syncing a document replaces all of its points, so re-ingestion and repeated
    syncs are idempotent and leave no stale chunks behind.
    """

    def __init__(self, engine: Engine, embedder: Embedder, index: VectorIndex) -> None:
        self.engine = engine
        self.embedder = embedder
        self.index = index

    def _snapshot(self, document_id: str) -> tuple[dict, list[DocumentChunkRow]] | None:
        with Session(self.engine) as session:
            row = session.execute(
                select(Document, Workspace.organization_id)
                .join(Workspace, Workspace.id == Document.workspace_id)
                .where(Document.id == document_id)
            ).first()
            if row is None or row[0].archived:
                return None
            document, workspace_org = row
            access = document_access(document, workspace_org)
            version_filter = (
                DocumentChunkRow.version_id == document.current_version_id
                if document.current_version_id
                else DocumentChunkRow.version_id.is_(None)
            )
            chunks = list(
                session.scalars(
                    select(DocumentChunkRow)
                    .where(DocumentChunkRow.document_id == document_id, version_filter)
                    .order_by(DocumentChunkRow.id)
                )
            )
            payload = {
                "organization_id": access.organization_id,
                "workspace_organization_id": access.workspace_organization_id,
                "classification": access.classification,
                "departments": list(access.departments),
                "projects": list(access.projects),
                "restricted_access": bool(access.restricted_access),
                "granted_users": list(access.granted_users),
                "archived": bool(access.archived),
            }
            return payload, [chunk for chunk in chunks if chunk.text.strip()]

    def sync_document(self, document_id: str) -> int:
        snapshot = self._snapshot(document_id)
        if snapshot is None:
            self.index.delete_document(document_id)
            return 0
        payload, chunks = snapshot
        vectors = self.embedder.embed_documents([chunk.text for chunk in chunks]) if chunks else []
        self.index.replace_document(
            document_id,
            [
                IndexedChunk(chunk.id, document_id, chunk.version_id, vector, payload)
                for chunk, vector in zip(chunks, vectors, strict=True)
            ],
        )
        return len(chunks)

    def rebuild(self, organization_id: str | None = None) -> dict[str, int]:
        """Recreate the index from PostgreSQL, the source of truth."""
        if organization_id is None:
            self.index.reset()
        with Session(self.engine) as session:
            statement = select(Document.id).order_by(Document.id)
            if organization_id:
                statement = statement.where(Document.organization_id == organization_id)
            document_ids = list(session.scalars(statement))
        chunks = sum(self.sync_document(document_id) for document_id in document_ids)
        return {"documents": len(document_ids), "chunks": chunks}

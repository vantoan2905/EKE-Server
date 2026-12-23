"""Authorization shared by every retriever that reads chunk text from PostgreSQL."""

from sqlalchemy import and_, func, or_, select, tuple_
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models import Document, DocumentChunkRow, Workspace
from eke_ops.infrastructure.database.models.document_version import DocumentVersion
from eke_ops.modules.identity.policy import check_authorization
from eke_ops.modules.knowledge.repository import document_access
from eke_ops.modules.knowledge.service.version_access import revision_scope
from eke_ops.modules.retrieval.ports import SearchHit, SearchRequest


def authorized_versions(session: Session, request: SearchRequest) -> list[tuple[str, str | None]]:
    """Return the (document, version) pairs whose text the principal may read now.

    Call inside a transaction: policy-bearing rows stay share-locked until it ends.
    """
    # Lock policy-bearing rows until text has been selected, so changes
    # cannot race the authorization decision in this transaction.
    statement = (
        select(Document, Workspace.organization_id)
        .join(Workspace, Workspace.id == Document.workspace_id)
        .where(Document.organization_id == request.principal.organization_id)
        .with_for_update(read=True, of=[Document, Workspace])
    )
    if request.document_id:
        statement = statement.where(Document.id == request.document_id)
    rows = session.execute(statement).all()
    allowed = []
    for document, workspace_org in rows:
        resource = document_access(document, workspace_org)
        if check_authorization(request.principal, "document:read", resource)[0]:
            version_id = request.version_id if request.document_id else document.current_version_id
            if version_id:
                version = session.get(DocumentVersion, version_id)
                if (
                    version is None
                    or version.document_id != document.id
                    or version.status != "ready"
                ):
                    continue
                if (
                    version_id != document.current_version_id
                    and not check_authorization(
                        request.principal,
                        "document:read",
                        revision_scope(
                            resource,
                            version.classification,
                            version.departments,
                            version.projects,
                        ),
                    )[0]
                ):
                    continue
            allowed.append((document.id, version_id))
    return allowed


def version_filter(allowed: list[tuple[str, str | None]]):
    return or_(
        tuple_(DocumentChunkRow.document_id, DocumentChunkRow.version_id).in_(
            [(document_id, version_id) for document_id, version_id in allowed if version_id]
        ),
        and_(
            DocumentChunkRow.version_id.is_(None),
            DocumentChunkRow.document_id.in_(
                [document_id for document_id, version_id in allowed if version_id is None]
            ),
        ),
    )


HIT_COLUMNS = (
    DocumentChunkRow.id,
    Document.id,
    Document.title,
    func.coalesce(DocumentVersion.number, Document.version),
    DocumentChunkRow.text,
    DocumentChunkRow.version_id,
    DocumentChunkRow.source_locations,
)


def hit_query(*extra):
    return (
        select(*HIT_COLUMNS, *extra)
        .join(Document, Document.id == DocumentChunkRow.document_id)
        .outerjoin(DocumentVersion, DocumentVersion.id == DocumentChunkRow.version_id)
    )


def to_hit(row, score: float, metadata: dict | None = None) -> SearchHit:
    return SearchHit(
        chunk_id=row[0],
        document_id=row[1],
        title=row[2],
        version=row[3],
        text=row[4],
        score=score,
        version_id=row[5],
        source_locations=row[6],
        metadata=metadata or {},
    )


def authorized_hits(
    session: Session, request: SearchRequest, chunk_ids: list[str]
) -> dict[str, SearchHit]:
    """Load candidate chunks found elsewhere, keeping only those readable now."""
    allowed = authorized_versions(session, request)
    if not allowed or not chunk_ids:
        return {}
    rows = session.execute(
        hit_query().where(DocumentChunkRow.id.in_(chunk_ids), version_filter(allowed))
    ).all()
    return {row[0]: to_hit(row, 0.0) for row in rows}


def load_authorized_hits(
    engine, request: SearchRequest, chunk_ids: list[str]
) -> dict[str, SearchHit]:
    with Session(engine) as session, session.begin():
        return authorized_hits(session, request, chunk_ids)


def read_document_hits(engine, principal, document_id: str, limit: int = 20) -> list[SearchHit]:
    """Return a readable document's current chunks in order, or raise DocumentNotFound."""
    from eke_ops.modules.knowledge.service.document_not_found import DocumentNotFound

    with Session(engine) as session, session.begin():
        allowed = [
            pair
            for pair in authorized_versions(session, SearchRequest(principal, "read", 1))
            if pair[0] == document_id
        ]
        if not allowed:
            raise DocumentNotFound()
        rows = session.execute(
            hit_query().where(version_filter(allowed)).order_by(DocumentChunkRow.id).limit(limit)
        ).all()
        return [to_hit(row, 0.0, {"retriever": "read_document"}) for row in rows]

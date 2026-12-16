"""Permission-aware PostgreSQL keyword retrieval."""

from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models import Document, DocumentChunkRow, Workspace
from eke_ops.modules.identity.policy import check_authorization
from eke_ops.modules.knowledge.repository import document_access
from eke_ops.modules.retrieval.ports import SearchHit, SearchRequest


class PostgresKeywordRetriever:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def search(self, request: SearchRequest) -> list[SearchHit]:
        if not request.query.strip() or not 1 <= request.top_k <= 20:
            raise ValueError("query must be nonempty and top_k must be between 1 and 20")
        with Session(self.engine) as session, session.begin():
            # Lock policy-bearing rows until text has been selected, so changes
            # cannot race the authorization decision in this transaction.
            rows = session.execute(
                select(Document, Workspace.organization_id)
                .join(Workspace, Workspace.id == Document.workspace_id)
                .where(Document.organization_id == request.principal.organization_id)
                .with_for_update(read=True, of=[Document, Workspace])
            ).all()
            allowed = []
            for document, workspace_org in rows:
                resource = document_access(document, workspace_org)
                if check_authorization(request.principal, "document:read", resource)[0]:
                    allowed.append(document.id)
            if not allowed:
                return []
            terms = func.plainto_tsquery("simple", request.query)
            vector = func.to_tsvector("simple", DocumentChunkRow.text)
            score = func.ts_rank_cd(vector, terms).label("score")
            matches = session.execute(
                select(
                    DocumentChunkRow.id,
                    Document.id,
                    Document.title,
                    Document.version,
                    DocumentChunkRow.text,
                    score,
                )
                .join(Document, Document.id == DocumentChunkRow.document_id)
                .where(Document.id.in_(allowed), vector.op("@@")(terms))
                .order_by(score.desc(), DocumentChunkRow.id)
                .limit(request.top_k)
            ).all()
            return [
                SearchHit(
                    chunk_id=row[0],
                    document_id=row[1],
                    title=row[2],
                    version=row[3],
                    text=row[4],
                    score=float(row[5]),
                )
                for row in matches
            ]

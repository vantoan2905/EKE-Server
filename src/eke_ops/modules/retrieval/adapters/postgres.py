"""Permission-aware PostgreSQL keyword retrieval."""

import re

from sqlalchemy import and_, func, or_, select, tuple_
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models import Document, DocumentChunkRow, Workspace
from eke_ops.infrastructure.database.models.document_version import DocumentVersion
from eke_ops.modules.identity.policy import check_authorization
from eke_ops.modules.knowledge.repository import DocumentRepository, document_access
from eke_ops.modules.knowledge.service.document_not_found import DocumentNotFound
from eke_ops.modules.knowledge.service.version_access import revision_scope
from eke_ops.modules.retrieval.ports import SearchHit, SearchRequest

# Common question words carry no evidence; matching them would rank every chunk.
STOP_WORDS = frozenset(
    """a an and are as at be by can do does for from has have how i in is it its
    me my of on or our please should tell that the their there these this to was we
    were what when where which who why will with would you your""".split()
)


def keyword_query(query: str):
    """Match any content word so natural-language questions find partial evidence.

    `ts_rank_cd` still ranks chunks that cover more of the question first.
    """
    words = list(dict.fromkeys(re.findall(r"\w+", query.lower())))
    words = ([word for word in words if word not in STOP_WORDS] or words)[:30]
    terms = func.plainto_tsquery("simple", words[0])
    for word in words[1:]:
        terms = terms.op("||")(func.plainto_tsquery("simple", word))
    return terms


class PostgresKeywordRetriever:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def search(self, request: SearchRequest) -> list[SearchHit]:
        if not re.search(r"\w", request.query) or not 1 <= request.top_k <= 20:
            raise ValueError("query must be nonempty and top_k must be between 1 and 20")
        with Session(self.engine) as session, session.begin():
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
                    version_id = (
                        request.version_id if request.document_id else document.current_version_id
                    )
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
            if not allowed:
                if request.document_id:
                    raise DocumentNotFound()
                return []
            terms = keyword_query(request.query)
            vector = func.to_tsvector("simple", DocumentChunkRow.text)
            score = func.ts_rank_cd(vector, terms).label("score")
            version_filter = or_(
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
            matches = session.execute(
                select(
                    DocumentChunkRow.id,
                    Document.id,
                    Document.title,
                    func.coalesce(DocumentVersion.number, Document.version),
                    DocumentChunkRow.text,
                    score,
                    DocumentChunkRow.version_id,
                    DocumentChunkRow.source_locations,
                )
                .join(Document, Document.id == DocumentChunkRow.document_id)
                .outerjoin(DocumentVersion, DocumentVersion.id == DocumentChunkRow.version_id)
                .where(version_filter, vector.op("@@")(terms))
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
                    version_id=row[6],
                    source_locations=row[7],
                )
                for row in matches
            ]

    def validate_citations(self, principal, citations) -> bool:
        with Session(self.engine) as session, session.begin():
            repository = DocumentRepository(session)
            for citation in citations:
                resource = repository.get(citation.document_id)
                if (
                    resource is None
                    or not check_authorization(principal, "document:read", resource)[0]
                ):
                    return False
                if citation.version_id:
                    version = session.get(DocumentVersion, citation.version_id)
                    if (
                        version is None
                        or version.document_id != resource.id
                        or version.status != "ready"
                    ):
                        return False
                    document = session.get(Document, resource.id)
                    if (
                        version.id != document.current_version_id
                        and not check_authorization(
                            principal,
                            "document:read",
                            revision_scope(
                                resource,
                                version.classification,
                                version.departments,
                                version.projects,
                            ),
                        )[0]
                    ):
                        return False
                chunk = session.get(DocumentChunkRow, citation.chunk_id)
                if (
                    chunk is None
                    or chunk.document_id != resource.id
                    or chunk.version_id != citation.version_id
                ):
                    return False
            return True

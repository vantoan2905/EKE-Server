"""Permission-aware PostgreSQL keyword retrieval."""

from sqlalchemy import func
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models import Document, DocumentChunkRow
from eke_ops.infrastructure.database.models.document_version import DocumentVersion
from eke_ops.modules.identity.policy import check_authorization
from eke_ops.modules.knowledge.repository import DocumentRepository
from eke_ops.modules.knowledge.service.document_not_found import DocumentNotFound
from eke_ops.modules.knowledge.service.version_access import revision_scope
from eke_ops.modules.retrieval.ports import SearchHit, SearchRequest
from eke_ops.modules.retrieval.text import content_words, has_words

from .authorized_scope import authorized_versions, hit_query, to_hit, version_filter


def keyword_query(query: str):
    """Match any content word so natural-language questions find partial evidence.

    `ts_rank_cd` still ranks chunks that cover more of the question first.
    """
    words = content_words(query, 30)
    terms = func.plainto_tsquery("simple", words[0])
    for word in words[1:]:
        terms = terms.op("||")(func.plainto_tsquery("simple", word))
    return terms


KEYWORD_RETRIEVER = "keyword-ts-1"


class PostgresKeywordRetriever:
    name = "keyword"

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def search(self, request: SearchRequest) -> list[SearchHit]:
        if not has_words(request.query) or not 1 <= request.top_k <= 20:
            raise ValueError("query must be nonempty and top_k must be between 1 and 20")
        with Session(self.engine) as session, session.begin():
            allowed = authorized_versions(session, request)
            if not allowed:
                if request.document_id:
                    raise DocumentNotFound()
                return []
            terms = keyword_query(request.query)
            vector = func.to_tsvector("simple", DocumentChunkRow.text)
            score = func.ts_rank_cd(vector, terms).label("score")
            matches = session.execute(
                hit_query(score)
                .where(version_filter(allowed), vector.op("@@")(terms))
                .order_by(score.desc(), DocumentChunkRow.id)
                .limit(request.top_k)
            ).all()
            return [to_hit(row, float(row[7]), {"retriever": KEYWORD_RETRIEVER}) for row in matches]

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

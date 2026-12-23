"""PostgreSQL storage and aggregates for traces."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models import AuditEvent, Trace

from .trace_record import TraceRecord


def _record(row: Trace) -> TraceRecord:
    return TraceRecord(
        id=row.id,
        organization_id=row.organization_id,
        user_id=row.user_id,
        kind=row.kind,
        status=row.status,
        latency_ms=row.latency_ms,
        question=row.question,
        retriever=row.retriever,
        answer_mode=row.answer_mode,
        terminated=row.terminated,
        error=row.error,
        input_tokens=row.input_tokens,
        output_tokens=row.output_tokens,
        chunk_ids=tuple(row.chunk_ids),
        cited_chunk_ids=tuple(row.cited_chunk_ids),
        steps=tuple(row.steps),
        created_at=row.created_at,
    )


class TraceRepository:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def save(self, record: TraceRecord) -> None:
        with Session(self.engine) as session, session.begin():
            session.add(
                Trace(
                    id=record.id,
                    organization_id=record.organization_id,
                    user_id=record.user_id,
                    kind=record.kind,
                    status=record.status,
                    question=record.question,
                    retriever=record.retriever,
                    answer_mode=record.answer_mode,
                    terminated=record.terminated,
                    error=record.error,
                    latency_ms=record.latency_ms,
                    input_tokens=record.input_tokens,
                    output_tokens=record.output_tokens,
                    chunk_ids=list(record.chunk_ids),
                    cited_chunk_ids=list(record.cited_chunk_ids),
                    steps=list(record.steps),
                )
            )

    def get(self, trace_id: str) -> TraceRecord | None:
        with Session(self.engine) as session:
            row = session.get(Trace, trace_id)
            return _record(row) if row else None

    def list(
        self,
        organization_id: str,
        user_id: str | None = None,
        kind: str | None = None,
        limit: int = 50,
    ) -> list[TraceRecord]:
        with Session(self.engine) as session:
            statement = select(Trace).where(Trace.organization_id == organization_id)
            if user_id:
                statement = statement.where(Trace.user_id == user_id)
            if kind:
                statement = statement.where(Trace.kind == kind)
            rows = session.scalars(
                statement.order_by(Trace.created_at.desc(), Trace.id.desc()).limit(limit)
            )
            return [_record(row) for row in rows]

    def summary(self, organization_id: str, user_id: str | None, hours: int) -> dict:
        """Request counts, errors, latency percentiles and tokens per kind, plus denials."""
        since = datetime.now(UTC) - timedelta(hours=hours)
        with Session(self.engine) as session:
            statement = (
                select(
                    Trace.kind,
                    func.count(),
                    func.count().filter(Trace.status == "error"),
                    func.count().filter(Trace.status == "denied"),
                    func.percentile_cont(0.5).within_group(Trace.latency_ms),
                    func.percentile_cont(0.95).within_group(Trace.latency_ms),
                    func.coalesce(func.sum(Trace.input_tokens), 0),
                    func.coalesce(func.sum(Trace.output_tokens), 0),
                )
                .where(Trace.organization_id == organization_id, Trace.created_at >= since)
                .group_by(Trace.kind)
            )
            if user_id:
                statement = statement.where(Trace.user_id == user_id)
            kinds = {
                kind: {
                    "requests": count,
                    "errors": errors,
                    "denied": denied,
                    "latency_ms_p50": round(p50 or 0, 1),
                    "latency_ms_p95": round(p95 or 0, 1),
                    "input_tokens": int(input_tokens),
                    "output_tokens": int(output_tokens),
                }
                for kind, count, errors, denied, p50, p95, input_tokens, output_tokens in (
                    session.execute(statement).all()
                )
            }
            denials = select(AuditEvent.reason, func.count()).where(
                AuditEvent.organization_id == organization_id,
                AuditEvent.allowed.is_(False),
                AuditEvent.created_at >= since,
            )
            if user_id:
                denials = denials.where(AuditEvent.user_id == user_id)
            return {
                "hours": hours,
                "kinds": kinds,
                "denials_by_reason": dict(
                    session.execute(denials.group_by(AuditEvent.reason)).all()
                ),
            }

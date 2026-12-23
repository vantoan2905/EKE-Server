from sqlalchemy import Boolean, Integer, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class ExperimentResult(Base):
    __tablename__ = "experiment_results"
    __table_args__ = {"schema": "eke_dev"}
    run_id: Mapped[str] = mapped_column(Text, primary_key=True)
    case_id: Mapped[str] = mapped_column(Text, primary_key=True)
    retrieved_chunk_ids: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    answer_citation_chunk_ids: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    latency_ms: Mapped[int] = mapped_column(Integer)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    metrics: Mapped[dict] = mapped_column(JSONB, default=dict)
    access_violation_chunk_ids: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    abstained: Mapped[bool] = mapped_column(Boolean, default=False)
    error: Mapped[str | None] = mapped_column(Text)

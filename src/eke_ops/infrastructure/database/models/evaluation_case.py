from sqlalchemy import Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class EvaluationCase(Base):
    __tablename__ = "evaluation_cases"
    __table_args__ = {"schema": "eke_dev"}
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    dataset_id: Mapped[str] = mapped_column(Text)
    user_id: Mapped[str] = mapped_column(Text)
    question: Mapped[str] = mapped_column(Text)
    authorized_relevant_chunk_ids: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    expected_answer: Mapped[str] = mapped_column(Text)
    expected_citation_chunk_ids: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)

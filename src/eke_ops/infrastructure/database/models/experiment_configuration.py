from sqlalchemy import Integer, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class ExperimentConfiguration(Base):
    __tablename__ = "experiment_configurations"
    __table_args__ = {"schema": "eke_dev"}
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    experiment_id: Mapped[str] = mapped_column(Text)
    retriever: Mapped[str] = mapped_column(Text)
    top_k: Mapped[int] = mapped_column(Integer)
    options: Mapped[dict] = mapped_column(JSONB, default=dict)

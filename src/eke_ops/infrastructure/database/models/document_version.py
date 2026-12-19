from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class DocumentVersion(Base):
    __tablename__ = "document_versions"
    __table_args__ = {"schema": "eke_dev"}
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    document_id: Mapped[str] = mapped_column(Text)
    number: Mapped[int] = mapped_column(Integer)
    author_user_id: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    parent_id: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    classification: Mapped[str] = mapped_column(Text)
    departments: Mapped[list[str]] = mapped_column(ARRAY(Text))
    projects: Mapped[list[str]] = mapped_column(ARRAY(Text))
    raw_markdown: Mapped[str] = mapped_column(Text, default="")
    markdown: Mapped[str] = mapped_column(Text, default="")
    source_locations: Mapped[list[dict]] = mapped_column(JSONB, default=list)
    fields: Mapped[list[dict]] = mapped_column(JSONB, default=list)
    image_urls: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict)
    pages: Mapped[int] = mapped_column(Integer, default=0)
    engine: Mapped[str] = mapped_column(Text)
    is_mock: Mapped[bool] = mapped_column(Boolean, default=False)
    source_hash: Mapped[str | None] = mapped_column(Text)

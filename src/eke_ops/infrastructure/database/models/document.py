from sqlalchemy import Boolean, Integer, Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base
from .document_access_grant import DocumentAccessGrant


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = {"schema": "eke_dev"}
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer)
    classification: Mapped[str] = mapped_column(Text)
    organization_id: Mapped[str] = mapped_column(Text)
    workspace_id: Mapped[str] = mapped_column(Text)
    owner_user_id: Mapped[str] = mapped_column(Text)
    departments: Mapped[list[str]] = mapped_column(ARRAY(Text))
    projects: Mapped[list[str]] = mapped_column(ARRAY(Text))
    restricted_access: Mapped[bool] = mapped_column(Boolean, default=False)
    document_type: Mapped[str] = mapped_column(Text, default="document")
    tags: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    current_version_id: Mapped[str | None] = mapped_column(Text)
    grants: Mapped[list[DocumentAccessGrant]] = relationship(
        lazy="selectin", cascade="all, delete-orphan"
    )

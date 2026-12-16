from sqlalchemy import Text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class DocumentChunkRow(Base):
    __tablename__ = "document_chunks"
    __table_args__ = {"schema": "eke_dev"}
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    document_id: Mapped[str] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)

"""An image extracted from a document, owned by one account."""

from uuid import UUID

from sqlalchemy import ForeignKey, LargeBinary, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class OCRImage(Base):
    __tablename__ = "ocr_images"
    __table_args__ = {"schema": "eke_dev"}
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("eke_dev.accounts.id"))
    media_type: Mapped[str] = mapped_column(Text)
    data: Mapped[bytes] = mapped_column(LargeBinary)

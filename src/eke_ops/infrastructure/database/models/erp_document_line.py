from decimal import Decimal

from sqlalchemy import Integer, Numeric, Text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class ErpDocumentLine(Base):
    __tablename__ = "erp_document_lines"
    __table_args__ = {"schema": "eke_dev"}
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    document_id: Mapped[str] = mapped_column(Text)
    idx: Mapped[int] = mapped_column(Integer)
    item_id: Mapped[str | None] = mapped_column(Text)
    qty: Mapped[Decimal] = mapped_column(Numeric(20, 6), default=0)
    rate: Mapped[Decimal] = mapped_column(Numeric(20, 6), default=0)
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), default=0)
    warehouse_id: Mapped[str | None] = mapped_column(Text)
    target_warehouse_id: Mapped[str | None] = mapped_column(Text)
    source_document_id: Mapped[str | None] = mapped_column(Text)
    source_line_id: Mapped[str | None] = mapped_column(Text)
    fulfilled_qty: Mapped[Decimal] = mapped_column(Numeric(20, 6), default=0)
    billed_qty: Mapped[Decimal] = mapped_column(Numeric(20, 6), default=0)

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, Numeric, SmallInteger, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class ErpDocument(Base):
    """Header of any ERP transaction; `doctype` selects its behavior."""

    __tablename__ = "erp_documents"
    __table_args__ = {"schema": "eke_dev"}
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    organization_id: Mapped[str] = mapped_column(Text)
    company_id: Mapped[str] = mapped_column(Text)
    doctype: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    docstatus: Mapped[int] = mapped_column(SmallInteger, default=0)
    status: Mapped[str] = mapped_column(Text, default="Draft")
    party_type: Mapped[str | None] = mapped_column(Text)
    party_id: Mapped[str | None] = mapped_column(Text)
    posting_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date)
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(9, 4), default=0)
    net_total: Mapped[Decimal] = mapped_column(Numeric(20, 2), default=0)
    tax_total: Mapped[Decimal] = mapped_column(Numeric(20, 2), default=0)
    grand_total: Mapped[Decimal] = mapped_column(Numeric(20, 2), default=0)
    outstanding_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), default=0)
    payment_type: Mapped[str | None] = mapped_column(Text)
    paid_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), default=0)
    account_id: Mapped[str | None] = mapped_column(Text)
    stock_entry_type: Mapped[str | None] = mapped_column(Text)
    amended_from: Mapped[str | None] = mapped_column(Text)
    remarks: Mapped[str] = mapped_column(Text, default="")
    created_by_user_id: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    modified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

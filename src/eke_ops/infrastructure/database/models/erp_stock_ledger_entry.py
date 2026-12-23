from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import BigInteger, Boolean, Date, DateTime, Numeric, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class ErpStockLedgerEntry(Base):
    __tablename__ = "erp_stock_ledger_entries"
    __table_args__ = {"schema": "eke_dev"}
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    organization_id: Mapped[str] = mapped_column(Text)
    company_id: Mapped[str] = mapped_column(Text)
    item_id: Mapped[str] = mapped_column(Text)
    warehouse_id: Mapped[str] = mapped_column(Text)
    posting_date: Mapped[date] = mapped_column(Date)
    voucher_type: Mapped[str] = mapped_column(Text)
    voucher_id: Mapped[str] = mapped_column(Text)
    voucher_line_id: Mapped[str | None] = mapped_column(Text)
    actual_qty: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    qty_after: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    incoming_rate: Mapped[Decimal] = mapped_column(Numeric(20, 6), default=0)
    valuation_rate: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    stock_value: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    stock_value_difference: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    is_cancelled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

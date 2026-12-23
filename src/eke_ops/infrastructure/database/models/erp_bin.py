from decimal import Decimal

from sqlalchemy import Numeric, Text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class ErpBin(Base):
    """Current quantity and moving-average value of one item in one warehouse."""

    __tablename__ = "erp_bins"
    __table_args__ = {"schema": "eke_dev"}
    item_id: Mapped[str] = mapped_column(Text, primary_key=True)
    warehouse_id: Mapped[str] = mapped_column(Text, primary_key=True)
    organization_id: Mapped[str] = mapped_column(Text)
    actual_qty: Mapped[Decimal] = mapped_column(Numeric(20, 6), default=0)
    valuation_rate: Mapped[Decimal] = mapped_column(Numeric(20, 6), default=0)
    stock_value: Mapped[Decimal] = mapped_column(Numeric(20, 2), default=0)

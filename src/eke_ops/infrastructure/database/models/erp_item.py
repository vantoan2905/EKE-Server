from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, Numeric, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class ErpItem(Base):
    __tablename__ = "erp_items"
    __table_args__ = {"schema": "eke_dev"}
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    organization_id: Mapped[str] = mapped_column(Text)
    code: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    item_group: Mapped[str] = mapped_column(Text, default="")
    uom: Mapped[str] = mapped_column(Text, default="Nos")
    is_stock_item: Mapped[bool] = mapped_column(Boolean, default=True)
    selling_rate: Mapped[Decimal] = mapped_column(Numeric(20, 6), default=0)
    buying_rate: Mapped[Decimal] = mapped_column(Numeric(20, 6), default=0)
    disabled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

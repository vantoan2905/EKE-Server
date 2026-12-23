from datetime import datetime

from sqlalchemy import DateTime, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class ErpCompany(Base):
    __tablename__ = "erp_companies"
    __table_args__ = {"schema": "eke_dev"}
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    organization_id: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    abbr: Mapped[str] = mapped_column(Text)
    currency: Mapped[str] = mapped_column(Text, default="USD")
    default_warehouse_id: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

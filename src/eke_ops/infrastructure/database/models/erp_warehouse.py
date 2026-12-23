from sqlalchemy import Boolean, Text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class ErpWarehouse(Base):
    __tablename__ = "erp_warehouses"
    __table_args__ = {"schema": "eke_dev"}
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    organization_id: Mapped[str] = mapped_column(Text)
    company_id: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    disabled: Mapped[bool] = mapped_column(Boolean, default=False)

from sqlalchemy import Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class ErpNamingSeries(Base):
    __tablename__ = "erp_naming_series"
    __table_args__ = {"schema": "eke_dev"}
    organization_id: Mapped[str] = mapped_column(Text, primary_key=True)
    prefix: Mapped[str] = mapped_column(Text, primary_key=True)
    current: Mapped[int] = mapped_column(Integer)

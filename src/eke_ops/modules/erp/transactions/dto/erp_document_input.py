from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .erp_line_input import ErpLineInput


class ErpDocumentInput(BaseModel):
    """Fields of any ERP document; each document type uses the ones that apply to it."""

    model_config = ConfigDict(extra="forbid")

    company_id: str
    party_id: str | None = None
    posting_date: date | None = None
    due_date: date | None = None
    tax_rate: Decimal = Field(default=Decimal(0), ge=0, le=100, decimal_places=4)
    payment_type: Literal["Receive", "Pay"] | None = None
    paid_amount: Decimal = Field(default=Decimal(0), ge=0, max_digits=20, decimal_places=2)
    account_id: str | None = None
    stock_entry_type: Literal["Material Receipt", "Material Issue", "Material Transfer"] | None = (
        None
    )
    remarks: str = Field(default="", max_length=2000)
    lines: list[ErpLineInput] = Field(default_factory=list, max_length=500)

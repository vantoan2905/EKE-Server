from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class ErpLineInput(BaseModel):
    """An item line, or for a payment entry, an `amount` allocated to an invoice."""

    model_config = ConfigDict(extra="forbid")

    item_id: str | None = None
    qty: Decimal = Field(default=Decimal(0), ge=0, max_digits=20, decimal_places=6)
    rate: Decimal | None = Field(default=None, ge=0, max_digits=20, decimal_places=6)
    amount: Decimal = Field(default=Decimal(0), ge=0, max_digits=20, decimal_places=2)
    warehouse_id: str | None = None
    target_warehouse_id: str | None = None
    source_document_id: str | None = None
    source_line_id: str | None = None

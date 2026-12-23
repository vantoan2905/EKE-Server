from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class ItemInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    name: str = Field(min_length=1, max_length=140)
    item_group: str = Field(default="", max_length=140)
    uom: str = Field(default="Nos", min_length=1, max_length=20)
    is_stock_item: bool = True
    selling_rate: Decimal = Field(default=Decimal(0), ge=0, max_digits=20, decimal_places=6)
    buying_rate: Decimal = Field(default=Decimal(0), ge=0, max_digits=20, decimal_places=6)
    disabled: bool = False

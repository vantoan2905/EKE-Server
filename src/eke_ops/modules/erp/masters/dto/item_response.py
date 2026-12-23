from decimal import Decimal

from pydantic import BaseModel

from ..item import Item


class ItemResponse(BaseModel):
    id: str
    code: str
    name: str
    item_group: str
    uom: str
    is_stock_item: bool
    selling_rate: Decimal
    buying_rate: Decimal
    disabled: bool

    @classmethod
    def of(cls, item: Item) -> "ItemResponse":
        return cls.model_validate(item, from_attributes=True)

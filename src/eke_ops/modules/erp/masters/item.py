from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True)
class Item:
    """A product or service. Only stock items move stock and carry a valuation."""

    id: str
    organization_id: str
    code: str
    name: str
    item_group: str = ""
    uom: str = "Nos"
    is_stock_item: bool = True
    selling_rate: Decimal = Decimal(0)
    buying_rate: Decimal = Decimal(0)
    disabled: bool = False
    created_at: datetime | None = None

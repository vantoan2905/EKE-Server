from decimal import Decimal

from pydantic import BaseModel


class StockBalanceRow(BaseModel):
    item_id: str
    item_code: str
    item_name: str
    warehouse_id: str
    warehouse: str
    actual_qty: Decimal
    valuation_rate: Decimal
    stock_value: Decimal

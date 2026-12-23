from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class StockLedgerRow(BaseModel):
    id: int
    posting_date: date
    item_id: str
    warehouse_id: str
    voucher_type: str
    voucher_id: str
    actual_qty: Decimal
    qty_after: Decimal
    incoming_rate: Decimal
    valuation_rate: Decimal
    stock_value: Decimal
    stock_value_difference: Decimal

from dataclasses import dataclass
from decimal import Decimal

from eke_ops.modules.erp.core.numbers import ZERO


@dataclass(frozen=True)
class StockMove:
    """A signed quantity change.

    Receipts are valued at `incoming_rate`, or at exactly `incoming_value` when a
    transfer must carry over the value it took out. Issues use the moving average.
    """

    item_id: str
    warehouse_id: str
    qty: Decimal
    incoming_rate: Decimal = ZERO
    incoming_value: Decimal | None = None
    line_id: str | None = None

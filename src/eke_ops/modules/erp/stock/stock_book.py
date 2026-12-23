from typing import Protocol

from eke_ops.modules.erp.core.voucher import Voucher

from .bin_state import BinState
from .stock_change import StockChange
from .stock_move import StockMove


class StockBook(Protocol):
    def move(self, voucher: Voucher, move: StockMove) -> StockChange: ...

    def reverse(self, voucher: Voucher) -> None:
        """Undo a voucher's quantity and value changes exactly."""
        ...

    def balance(self, item_id: str, warehouse_id: str) -> BinState: ...

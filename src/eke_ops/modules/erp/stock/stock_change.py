from dataclasses import dataclass
from decimal import Decimal

from .bin_state import BinState


@dataclass(frozen=True)
class StockChange:
    """The bin after a move and the change in stock value it caused."""

    state: BinState
    value_difference: Decimal

    @property
    def rate(self) -> Decimal:
        return self.state.valuation_rate

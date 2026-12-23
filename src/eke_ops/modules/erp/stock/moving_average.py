from decimal import Decimal

from eke_ops.modules.erp.core import ErpValidationError, money, quantity

from .bin_state import BinState
from .stock_change import StockChange

RATE = Decimal("0.000001")


class MovingAverage:
    """Moving-average valuation without negative stock, ERPNext's default."""

    def apply(
        self,
        state: BinState,
        qty: Decimal,
        incoming_rate: Decimal,
        incoming_value: Decimal | None = None,
    ) -> StockChange:
        qty = quantity(qty)
        after = state.actual_qty + qty
        if after < 0:
            raise ErpValidationError(
                f"insufficient stock: {state.actual_qty} available, {-qty} required"
            )
        if qty >= 0:
            difference = money(
                incoming_value if incoming_value is not None else qty * incoming_rate
            )
        elif after == 0:
            difference = -state.stock_value  # Clear rounding left in the bin.
        else:
            difference = money(qty * state.valuation_rate)
        return self.change(state, qty, difference)

    def change(self, state: BinState, qty: Decimal, difference: Decimal) -> StockChange:
        """Apply an exact quantity and value change, as cancellations do."""
        after = quantity(state.actual_qty + qty)
        if after < 0:
            raise ErpValidationError("cancelling would make stock negative")
        value = money(state.stock_value + difference)
        rate = (value / after).quantize(RATE) if after > 0 else state.valuation_rate
        return StockChange(BinState(after, rate, value), money(difference))

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models import ErpBin, ErpStockLedgerEntry
from eke_ops.modules.erp.core.voucher import Voucher

from .bin_state import BinState
from .moving_average import MovingAverage
from .stock_change import StockChange
from .stock_move import StockMove


class SqlStockBook:
    """Stock ledger entries plus a locked bin per item and warehouse."""

    def __init__(self, session: Session, valuation: MovingAverage | None = None) -> None:
        self.session = session
        self.valuation = valuation or MovingAverage()

    def _bin(self, organization_id: str, item_id: str, warehouse_id: str) -> ErpBin:
        self.session.execute(
            insert(ErpBin)
            .values(item_id=item_id, warehouse_id=warehouse_id, organization_id=organization_id)
            .on_conflict_do_nothing()
        )
        return self.session.scalars(
            select(ErpBin)
            .where(ErpBin.item_id == item_id, ErpBin.warehouse_id == warehouse_id)
            .with_for_update()
        ).one()

    def _record(
        self,
        voucher: Voucher,
        item_id: str,
        warehouse_id: str,
        qty,
        incoming_rate,
        change: StockChange,
        line_id: str | None,
        cancelled: bool = False,
    ) -> None:
        row = self._bin(voucher.organization_id, item_id, warehouse_id)
        row.actual_qty = change.state.actual_qty
        row.valuation_rate = change.state.valuation_rate
        row.stock_value = change.state.stock_value
        self.session.add(
            ErpStockLedgerEntry(
                organization_id=voucher.organization_id,
                company_id=voucher.company_id,
                item_id=item_id,
                warehouse_id=warehouse_id,
                posting_date=voucher.posting_date,
                voucher_type=voucher.doctype,
                voucher_id=voucher.id,
                voucher_line_id=line_id,
                actual_qty=qty,
                qty_after=change.state.actual_qty,
                incoming_rate=incoming_rate,
                valuation_rate=change.state.valuation_rate,
                stock_value=change.state.stock_value,
                stock_value_difference=change.value_difference,
                is_cancelled=cancelled,
            )
        )
        self.session.flush()

    def move(self, voucher: Voucher, move: StockMove) -> StockChange:
        state = self._state(self._bin(voucher.organization_id, move.item_id, move.warehouse_id))
        change = self.valuation.apply(state, move.qty, move.incoming_rate, move.incoming_value)
        self._record(
            voucher,
            move.item_id,
            move.warehouse_id,
            move.qty,
            move.incoming_rate,
            change,
            move.line_id,
        )
        return change

    def reverse(self, voucher: Voucher) -> None:
        originals = self.session.scalars(
            select(ErpStockLedgerEntry)
            .where(
                ErpStockLedgerEntry.voucher_id == voucher.id,
                ErpStockLedgerEntry.is_cancelled.is_(False),
            )
            .order_by(ErpStockLedgerEntry.id.desc())
        ).all()
        for row in originals:
            state = self._state(self._bin(voucher.organization_id, row.item_id, row.warehouse_id))
            change = self.valuation.change(state, -row.actual_qty, -row.stock_value_difference)
            self._record(
                voucher,
                row.item_id,
                row.warehouse_id,
                -row.actual_qty,
                row.incoming_rate,
                change,
                row.voucher_line_id,
                cancelled=True,
            )
        self.session.execute(
            update(ErpStockLedgerEntry)
            .where(ErpStockLedgerEntry.id.in_([row.id for row in originals]))
            .values(is_cancelled=True)
        )
        self.session.flush()

    def balance(self, item_id: str, warehouse_id: str) -> BinState:
        row = self.session.get(ErpBin, (item_id, warehouse_id))
        return self._state(row) if row else BinState()

    @staticmethod
    def _state(row: ErpBin) -> BinState:
        return BinState(row.actual_qty, row.valuation_rate, row.stock_value)

from datetime import date

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models import (
    ErpBin,
    ErpItem,
    ErpStockLedgerEntry,
    ErpWarehouse,
)

from .dto import StockBalanceRow, StockLedgerRow


class StockReports:
    def __init__(self, session: Session) -> None:
        self.session = session

    def stock_balance(
        self, company_id: str, warehouse_id: str | None = None
    ) -> list[StockBalanceRow]:
        statement = (
            select(ErpBin, ErpItem.code, ErpItem.name, ErpWarehouse.name)
            .join(ErpItem, ErpItem.id == ErpBin.item_id)
            .join(ErpWarehouse, ErpWarehouse.id == ErpBin.warehouse_id)
            .where(
                ErpWarehouse.company_id == company_id,
                or_(ErpBin.actual_qty != 0, ErpBin.stock_value != 0),
            )
            .order_by(ErpItem.code, ErpWarehouse.name)
        )
        if warehouse_id:
            statement = statement.where(ErpBin.warehouse_id == warehouse_id)
        return [
            StockBalanceRow(
                item_id=row.item_id,
                item_code=code,
                item_name=name,
                warehouse_id=row.warehouse_id,
                warehouse=warehouse,
                actual_qty=row.actual_qty,
                valuation_rate=row.valuation_rate,
                stock_value=row.stock_value,
            )
            for row, code, name, warehouse in self.session.execute(statement)
        ]

    def stock_ledger(
        self,
        company_id: str,
        from_date: date,
        to_date: date,
        item_id: str | None = None,
        warehouse_id: str | None = None,
        limit: int = 500,
    ) -> list[StockLedgerRow]:
        statement = select(ErpStockLedgerEntry).where(
            ErpStockLedgerEntry.company_id == company_id,
            ErpStockLedgerEntry.is_cancelled.is_(False),
            ErpStockLedgerEntry.posting_date.between(from_date, to_date),
        )
        if item_id:
            statement = statement.where(ErpStockLedgerEntry.item_id == item_id)
        if warehouse_id:
            statement = statement.where(ErpStockLedgerEntry.warehouse_id == warehouse_id)
        rows = self.session.scalars(statement.order_by(ErpStockLedgerEntry.id).limit(limit))
        return [StockLedgerRow.model_validate(row, from_attributes=True) for row in rows]

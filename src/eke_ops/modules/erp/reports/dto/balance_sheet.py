from datetime import date
from decimal import Decimal

from pydantic import BaseModel

from .statement_line import StatementLine


class BalanceSheet(BaseModel):
    """Assets equal liabilities plus equity, including profit not yet closed."""

    as_of: date
    assets: Decimal
    liabilities: Decimal
    equity: Decimal
    unclosed_profit: Decimal
    lines: list[StatementLine]

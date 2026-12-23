from datetime import date
from decimal import Decimal

from pydantic import BaseModel

from .statement_line import StatementLine


class ProfitAndLoss(BaseModel):
    from_date: date
    to_date: date
    income: Decimal
    expense: Decimal
    net_profit: Decimal
    lines: list[StatementLine]

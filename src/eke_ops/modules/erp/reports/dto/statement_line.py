from decimal import Decimal

from pydantic import BaseModel


class StatementLine(BaseModel):
    account_id: str
    account: str
    root_type: str
    amount: Decimal

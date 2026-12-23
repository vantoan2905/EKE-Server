from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class AgingRow(BaseModel):
    document_id: str
    name: str
    party_id: str
    party: str
    posting_date: date
    due_date: date
    grand_total: Decimal
    outstanding_amount: Decimal
    days_overdue: int
    bucket: str

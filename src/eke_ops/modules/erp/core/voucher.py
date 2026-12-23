from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Voucher:
    """The document a ledger posting belongs to."""

    organization_id: str
    company_id: str
    doctype: str
    id: str
    posting_date: date

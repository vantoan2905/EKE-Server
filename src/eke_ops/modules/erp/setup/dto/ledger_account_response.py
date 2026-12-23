from pydantic import BaseModel

from ..account import Account


class LedgerAccountResponse(BaseModel):
    id: str
    company_id: str
    name: str
    root_type: str
    parent_id: str | None
    account_type: str
    is_group: bool
    role: str | None

    @classmethod
    def of(cls, account: Account) -> "LedgerAccountResponse":
        return cls.model_validate(account, from_attributes=True)

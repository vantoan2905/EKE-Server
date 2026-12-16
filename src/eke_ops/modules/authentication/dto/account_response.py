from pydantic import BaseModel


class AccountResponse(BaseModel):
    id: str
    email: str
    display_name: str

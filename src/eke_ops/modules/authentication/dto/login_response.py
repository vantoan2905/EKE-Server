from pydantic import BaseModel, Field

from .account_response import AccountResponse


class LoginResponse(BaseModel):
    access_token: str = Field(repr=False)
    token_type: str
    expires_in: int
    user: AccountResponse

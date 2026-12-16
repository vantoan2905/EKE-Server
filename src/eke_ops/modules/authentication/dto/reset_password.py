from pydantic import BaseModel, Field


class ResetPassword(BaseModel):
    token: str = Field(repr=False, min_length=32, max_length=256)
    password: str = Field(repr=False, min_length=8, max_length=128)

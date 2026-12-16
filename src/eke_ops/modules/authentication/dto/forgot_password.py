from pydantic import BaseModel, Field


class ForgotPassword(BaseModel):
    email: str = Field(min_length=3, max_length=254)

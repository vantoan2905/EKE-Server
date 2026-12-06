"""HTTP request and response contracts."""
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    database: str


class DocumentSummary(BaseModel):
    id: str
    title: str
    version: int
    classification: str


class DocumentChunk(BaseModel):
    id: str
    text: str


class DocumentResponse(DocumentSummary):
    chunks: list[DocumentChunk]


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)


class Registration(Credentials):
    display_name: str = Field(min_length=1, max_length=60)


class ForgotPassword(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class ResetPassword(BaseModel):
    token: str = Field(min_length=32, max_length=256)
    password: str = Field(min_length=8, max_length=128)


class AccountResponse(BaseModel):
    id: str
    email: str
    display_name: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str
    expires_in: int
    user: AccountResponse


class MessageResponse(BaseModel):
    detail: str

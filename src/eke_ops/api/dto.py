"""HTTP request and response contracts."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    database: str

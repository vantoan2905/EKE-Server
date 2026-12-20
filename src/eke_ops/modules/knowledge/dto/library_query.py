from typing import Literal

from pydantic import BaseModel, Field


class LibraryQuery(BaseModel):
    query: str = Field(default="", max_length=500)
    document_type: str | None = None
    media_type: Literal["application/pdf", "image/png", "image/jpeg", "image/webp"] | None = None
    tag: str | None = None
    workspace_id: str | None = None
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=25, ge=1, le=100)

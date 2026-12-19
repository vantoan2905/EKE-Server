from datetime import datetime

from pydantic import BaseModel


class VersionSummary(BaseModel):
    id: str
    number: int
    status: str
    created_at: datetime
    author_user_id: str
    parent_id: str | None
    revision: int

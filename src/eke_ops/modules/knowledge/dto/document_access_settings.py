from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class DocumentAccessSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    classification: Literal["internal", "confidential"]
    departments: list[str] = Field(default_factory=list, max_length=100)
    projects: list[str] = Field(default_factory=list, max_length=100)
    restricted_access: bool = False
    granted_users: list[str] = Field(default_factory=list, max_length=1000)

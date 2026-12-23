from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class MembershipSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal[
        "Platform Admin",
        "Organization Admin",
        "Knowledge Manager",
        "AI Engineer",
        "Evaluator",
        "Employee",
        "Accounts Manager",
        "Sales Manager",
        "Purchase Manager",
        "Stock Manager",
    ]
    departments: list[str] = Field(default_factory=list, max_length=100)
    projects: list[str] = Field(default_factory=list, max_length=100)

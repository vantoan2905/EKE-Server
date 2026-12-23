from pydantic import BaseModel, ConfigDict, Field


class CompanyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=140)
    abbr: str = Field(min_length=1, max_length=10, pattern=r"^[A-Za-z0-9]+$")
    currency: str = Field(default="USD", pattern=r"^[A-Za-z]{3}$")

from pydantic import BaseModel, ConfigDict, Field


class FieldCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: str = Field(min_length=1, max_length=80, pattern=r"^[a-z][a-z0-9_]*$")
    value: str = Field(min_length=1, max_length=512)
    source: str = Field(pattern=r"^block_[0-9]+$")
    evidence: str = Field(min_length=1, max_length=1024)

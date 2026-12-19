from pydantic import BaseModel, Field


class VersionReview(BaseModel):
    revision: int = Field(ge=0)
    markdown: str = Field(max_length=500_000)
    reviewed_values: list[str | None] = Field(default_factory=list, max_length=1000)

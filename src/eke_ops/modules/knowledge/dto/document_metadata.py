from pydantic import BaseModel, ConfigDict, Field


class DocumentMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=255)
    document_type: str = Field(default="document", min_length=1, max_length=80)
    tags: list[str] = Field(default_factory=list, max_length=50)

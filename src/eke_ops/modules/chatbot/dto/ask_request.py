from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AskRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)
    document_id: str | None = None
    version_id: str | None = None
    mode: Literal["extractive", "slm", "openai"] | None = None

    @model_validator(mode="after")
    def validate_scope(self):
        if (self.document_id is None) != (self.version_id is None):
            raise ValueError("Document and version must be specified together")
        return self

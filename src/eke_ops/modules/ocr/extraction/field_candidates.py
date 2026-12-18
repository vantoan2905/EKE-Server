from pydantic import BaseModel, ConfigDict, Field

from .field_candidate import FieldCandidate


class FieldCandidates(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    fields: list[FieldCandidate] = Field(max_length=48)

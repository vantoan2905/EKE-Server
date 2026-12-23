from pydantic import BaseModel, Field


class RunCreate(BaseModel):
    configuration_id: str = Field(min_length=1, max_length=200)
    background: bool = Field(
        default=False, description="Queue the run for the worker instead of waiting for it"
    )

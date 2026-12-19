from pydantic import BaseModel, Field


class PublishRequest(BaseModel):
    revision: int = Field(ge=0)

from pydantic import BaseModel, ConfigDict, Field


class WarehouseInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company_id: str
    name: str = Field(min_length=1, max_length=140)
    disabled: bool = False

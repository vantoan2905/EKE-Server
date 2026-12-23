from pydantic import BaseModel, ConfigDict, Field


class PartyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=140)
    party_group: str = Field(default="", max_length=140)
    tax_id: str = Field(default="", max_length=60)
    email: str = Field(default="", max_length=254)
    disabled: bool = False

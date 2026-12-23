from pydantic import BaseModel, ConfigDict, Field


class LedgerAccountInput(BaseModel):
    """A custom account under an existing group, such as a second bank account."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=140)
    parent_id: str
    account_type: str = Field(default="", max_length=60)
    is_group: bool = False

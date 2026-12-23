from pydantic import BaseModel

from ..party import Party


class PartyResponse(BaseModel):
    id: str
    party_type: str
    name: str
    party_group: str
    tax_id: str
    email: str
    disabled: bool

    @classmethod
    def of(cls, party: Party) -> "PartyResponse":
        return cls.model_validate(party, from_attributes=True)

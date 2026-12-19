from pydantic import Field

from .membership_settings import MembershipSettings


class MembershipCreate(MembershipSettings):
    email: str = Field(min_length=1, max_length=254)

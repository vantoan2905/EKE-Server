from .membership_settings import MembershipSettings


class MemberResponse(MembershipSettings):
    user_id: str
    name: str
    email: str | None = None

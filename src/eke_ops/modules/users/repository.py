"""Persistence for the server-assigned document identity."""

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models import User
from eke_ops.modules.identity.policy import Principal


class UserRepository:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def find_principal(self, user_id: str) -> Principal | None:
        with Session(self.engine) as session:
            user = session.get(User, user_id)
            if user is None:
                return None
            return Principal(
                user_id=user.id,
                organization_id=user.organization_id,
                role=user.role,
                departments=frozenset(user.departments),
                projects=frozenset(user.projects),
            )

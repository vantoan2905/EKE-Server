"""Persistence for the server-assigned document identity."""
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models import User
from eke_ops.infrastructure.database.session import engine
from eke_ops.modules.identity.policy import Principal


def find_principal(user_id: str) -> Principal | None:
    with Session(engine) as session:
        user = session.get(User, user_id)
        if user is None:
            return None
        return Principal(user_id=user.id, organization_id=user.organization_id, role=user.role,
                         departments=frozenset(user.departments), projects=frozenset(user.projects))

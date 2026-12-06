"""Explicit local fixture identity, disabled unless ENABLE_DEMO_AUTH=true."""

from fastapi import HTTPException, Request
from sqlalchemy import text

from eke_ops.core.config import settings
from eke_ops.infrastructure.db.session import engine
from eke_ops.modules.identity.policy import Principal


def get_demo_principal(request: Request) -> Principal:
    if not settings.enable_demo_auth:
        raise HTTPException(status_code=503, detail="authentication is not configured")
    user_id = request.state.account.get("user_id")
    if not user_id:
        raise HTTPException(status_code=403, detail="account has no document identity")
    with engine.connect() as connection:
        user = connection.execute(
            text("SELECT * FROM eke_dev.users WHERE id = :user_id"),
            {"user_id": user_id},
        ).mappings().first()
    if user is None:
        raise HTTPException(status_code=403, detail="unknown document identity")
    return Principal(
        user_id=user["id"],
        organization_id=user["organization_id"],
        role=user["role"],
        departments=frozenset(user["departments"]),
        projects=frozenset(user["projects"]),
    )

"""Persist decisions without storing document text."""
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models import AuditEvent
from eke_ops.infrastructure.database.session import engine
from eke_ops.modules.identity.policy import Principal


def record_decision(
    principal: Principal, action: str, resource_type: str, resource_id: str | None,
    allowed: bool, reason: str,
) -> None:
    with Session(engine) as session, session.begin():
        session.add(AuditEvent(user_id=principal.user_id, organization_id=principal.organization_id,
                               action=action, resource_type=resource_type, resource_id=resource_id,
                               allowed=allowed, reason=reason))

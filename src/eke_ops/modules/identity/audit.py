"""Persist decisions without storing document text."""

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models import AuditEvent
from eke_ops.modules.identity.policy import Principal


class AuditRecorder:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def record_decision(
        self,
        principal: Principal,
        action: str,
        resource_type: str,
        resource_id: str | None,
        allowed: bool,
        reason: str,
    ) -> None:
        with Session(self.engine) as session, session.begin():
            session.add(
                AuditEvent(
                    user_id=principal.user_id,
                    organization_id=principal.organization_id,
                    action=action,
                    resource_type=resource_type,
                    resource_id=resource_id,
                    allowed=allowed,
                    reason=reason,
                )
            )

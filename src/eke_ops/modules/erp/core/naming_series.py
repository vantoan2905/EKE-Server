from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models import ErpNamingSeries


class NamingSeries:
    """Allocate gap-free names such as `SO-2026-00001` inside the caller's transaction.

    The counter row stays locked until the transaction ends, so a rolled-back
    document does not consume a number.
    """

    def __init__(self, session: Session) -> None:
        self.session = session

    def next(self, organization_id: str, prefix: str) -> str:
        statement = (
            insert(ErpNamingSeries)
            .values(organization_id=organization_id, prefix=prefix, current=1)
            .on_conflict_do_update(
                index_elements=[ErpNamingSeries.organization_id, ErpNamingSeries.prefix],
                set_={"current": ErpNamingSeries.current + 1},
            )
            .returning(ErpNamingSeries.current)
        )
        return f"{prefix}{self.session.execute(statement).scalar_one():05d}"

from dataclasses import asdict, fields
from typing import Any, ClassVar

from sqlalchemy import Select, select
from sqlalchemy.orm import Session


class MasterRepository[R, M]:
    """Tenant-scoped persistence for master records whose fields mirror their columns."""

    model: ClassVar[type]
    record: ClassVar[type]

    def __init__(self, session: Session) -> None:
        self.session = session

    def to_record(self, row: M) -> R:
        return self.record(**{f.name: getattr(row, f.name) for f in fields(self.record)})

    def get(self, organization_id: str, record_id: str) -> R | None:
        row = self.session.get(self.model, record_id)
        if row is None or row.organization_id != organization_id:
            return None
        return self.to_record(row)

    def save(self, record: R) -> R:
        values: dict[str, Any] = {k: v for k, v in asdict(record).items() if v is not None}
        values.pop("created_at", None)
        self.session.merge(self.model(**values))
        self.session.flush()
        return self.get(values["organization_id"], values["id"])

    def _query(self, organization_id: str) -> Select:
        return select(self.model).where(self.model.organization_id == organization_id)

    def _all(self, statement: Select) -> list[R]:
        return [self.to_record(row) for row in self.session.scalars(statement)]

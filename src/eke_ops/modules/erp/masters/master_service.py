from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import ClassVar

from pydantic import BaseModel

from eke_ops.modules.erp.core import ErpAccess, ErpNotFound, new_id
from eke_ops.modules.erp.erp_unit_of_work import ErpUnitOfWork
from eke_ops.modules.identity.policy import Principal

from .master_repository import MasterRepository


class MasterService[R](ABC):
    """Read with `erp:read`; create and update with `write_action`. No deletes: disable."""

    resource: ClassVar[str]
    id_prefix: ClassVar[str]
    write_action: ClassVar[str] = "erp:masters"

    def __init__(self, unit_of_work: Callable[[], ErpUnitOfWork], access: ErpAccess) -> None:
        self.unit_of_work = unit_of_work
        self.access = access

    @abstractmethod
    def repository(self, uow: ErpUnitOfWork) -> MasterRepository: ...

    @abstractmethod
    def build(self, principal: Principal, body: BaseModel, record_id: str) -> R: ...

    def validate(self, uow: ErpUnitOfWork, principal: Principal, record: R) -> None:
        """Check references, such as a warehouse's company."""
        return None

    def validate_change(self, existing: R, record: R) -> None:
        """Reject changes to fields that are fixed after creation."""
        return None

    def matches(self, record: R) -> bool:
        return True

    def _existing(self, uow: ErpUnitOfWork, principal: Principal, record_id: str) -> R:
        record = self.repository(uow).get(principal.organization_id, record_id)
        if record is None or not self.matches(record):
            raise ErpNotFound(f"{self.resource.removeprefix('erp_')} not found")
        return record

    def get(self, principal: Principal, record_id: str) -> R:
        self.access.require(principal, "erp:read", self.resource, record_id)
        with self.unit_of_work() as uow:
            return self._existing(uow, principal, record_id)

    def create(self, principal: Principal, body: BaseModel) -> R:
        self.access.require(principal, self.write_action, self.resource)
        with self.unit_of_work() as uow:
            record = self.build(principal, body, new_id(self.id_prefix))
            self.validate(uow, principal, record)
            saved = self.repository(uow).save(record)
        self.access.record(principal, self.write_action, self.resource, saved.id, "created")
        return saved

    def update(self, principal: Principal, record_id: str, body: BaseModel) -> R:
        self.access.require(principal, self.write_action, self.resource, record_id)
        with self.unit_of_work() as uow:
            existing = self._existing(uow, principal, record_id)
            record = self.build(principal, body, record_id)
            self.validate_change(existing, record)
            self.validate(uow, principal, record)
            saved = self.repository(uow).save(record)
        self.access.record(principal, self.write_action, self.resource, record_id, "updated")
        return saved

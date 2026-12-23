from eke_ops.modules.erp.core import ErpValidationError
from eke_ops.modules.erp.erp_unit_of_work import ErpUnitOfWork
from eke_ops.modules.identity.policy import Principal

from .dto import WarehouseInput
from .master_service import MasterService
from .warehouse import Warehouse
from .warehouse_repository import WarehouseRepository


class WarehouseService(MasterService[Warehouse]):
    resource = "erp_warehouse"
    id_prefix = "warehouse"
    write_action = "erp:setup"

    def repository(self, uow: ErpUnitOfWork) -> WarehouseRepository:
        return uow.warehouses

    def build(self, principal: Principal, body: WarehouseInput, record_id: str) -> Warehouse:
        return Warehouse(
            id=record_id, organization_id=principal.organization_id, **body.model_dump()
        )

    def validate(self, uow: ErpUnitOfWork, principal: Principal, record: Warehouse) -> None:
        if uow.companies.get(principal.organization_id, record.company_id) is None:
            raise ErpValidationError("unknown company")

    def validate_change(self, existing: Warehouse, record: Warehouse) -> None:
        if existing.company_id != record.company_id:
            raise ErpValidationError("a warehouse cannot move to another company")

    def list(self, principal: Principal, company_id: str | None = None) -> list[Warehouse]:
        self.access.require(principal, "erp:read", self.resource)
        with self.unit_of_work() as uow:
            return uow.warehouses.list(principal.organization_id, company_id)

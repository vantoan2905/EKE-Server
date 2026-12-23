from eke_ops.infrastructure.database.models import ErpWarehouse

from .master_repository import MasterRepository
from .warehouse import Warehouse


class WarehouseRepository(MasterRepository[Warehouse, ErpWarehouse]):
    model = ErpWarehouse
    record = Warehouse

    def list(self, organization_id: str, company_id: str | None = None) -> list[Warehouse]:
        statement = self._query(organization_id)
        if company_id:
            statement = statement.where(ErpWarehouse.company_id == company_id)
        return self._all(statement.order_by(ErpWarehouse.name))

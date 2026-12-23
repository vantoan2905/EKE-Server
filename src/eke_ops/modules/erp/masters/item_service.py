from eke_ops.modules.erp.erp_unit_of_work import ErpUnitOfWork
from eke_ops.modules.identity.policy import Principal

from .dto import ItemInput
from .item import Item
from .item_repository import ItemRepository
from .master_service import MasterService


class ItemService(MasterService[Item]):
    resource = "erp_item"
    id_prefix = "item"

    def repository(self, uow: ErpUnitOfWork) -> ItemRepository:
        return uow.items

    def build(self, principal: Principal, body: ItemInput, record_id: str) -> Item:
        return Item(id=record_id, organization_id=principal.organization_id, **body.model_dump())

    def list(
        self, principal: Principal, search: str | None = None, include_disabled: bool = False
    ) -> list[Item]:
        self.access.require(principal, "erp:read", self.resource)
        with self.unit_of_work() as uow:
            return uow.items.list(principal.organization_id, search, include_disabled)

from sqlalchemy import or_

from eke_ops.infrastructure.database.models import ErpItem

from .item import Item
from .master_repository import MasterRepository


class ItemRepository(MasterRepository[Item, ErpItem]):
    model = ErpItem
    record = Item

    def list(
        self, organization_id: str, search: str | None = None, include_disabled: bool = False
    ) -> list[Item]:
        statement = self._query(organization_id)
        if search:
            pattern = f"%{search}%"
            statement = statement.where(
                or_(ErpItem.code.ilike(pattern), ErpItem.name.ilike(pattern))
            )
        if not include_disabled:
            statement = statement.where(ErpItem.disabled.is_(False))
        return self._all(statement.order_by(ErpItem.code))

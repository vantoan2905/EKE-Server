from eke_ops.modules.erp.masters.item import Item
from eke_ops.modules.erp.masters.item_repository import ItemRepository
from eke_ops.modules.erp.masters.party import Party
from eke_ops.modules.erp.masters.party_repository import PartyRepository
from eke_ops.modules.erp.masters.warehouse import Warehouse
from eke_ops.modules.erp.masters.warehouse_repository import WarehouseRepository
from eke_ops.modules.erp.setup.account import Account
from eke_ops.modules.erp.setup.account_repository import AccountRepository


class SqlMasterDirectory:
    def __init__(
        self,
        organization_id: str,
        items: ItemRepository,
        parties: PartyRepository,
        warehouses: WarehouseRepository,
        accounts: AccountRepository,
    ) -> None:
        self.organization_id = organization_id
        self.items = items
        self.parties = parties
        self.warehouses = warehouses
        self.accounts = accounts

    def item(self, item_id: str) -> Item | None:
        return self.items.get(self.organization_id, item_id)

    def party(self, party_id: str) -> Party | None:
        return self.parties.get(self.organization_id, party_id)

    def warehouse(self, warehouse_id: str) -> Warehouse | None:
        return self.warehouses.get(self.organization_id, warehouse_id)

    def account(self, account_id: str) -> Account | None:
        return self.accounts.get(self.organization_id, account_id)

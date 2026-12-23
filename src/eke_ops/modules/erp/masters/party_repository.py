from eke_ops.infrastructure.database.models import ErpParty

from .master_repository import MasterRepository
from .party import Party


class PartyRepository(MasterRepository[Party, ErpParty]):
    model = ErpParty
    record = Party

    def list(
        self,
        organization_id: str,
        party_type: str,
        search: str | None = None,
        include_disabled: bool = False,
    ) -> list[Party]:
        statement = self._query(organization_id).where(ErpParty.party_type == party_type)
        if search:
            statement = statement.where(ErpParty.name.ilike(f"%{search}%"))
        if not include_disabled:
            statement = statement.where(ErpParty.disabled.is_(False))
        return self._all(statement.order_by(ErpParty.name))

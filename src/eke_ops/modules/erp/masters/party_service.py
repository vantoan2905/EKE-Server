from eke_ops.modules.erp.erp_unit_of_work import ErpUnitOfWork
from eke_ops.modules.identity.policy import Principal

from .dto import PartyInput
from .master_service import MasterService
from .party import Party
from .party_repository import PartyRepository


class PartyService(MasterService[Party]):
    """Customers or suppliers, depending on `party_type`."""

    resource = "erp_party"
    id_prefix = "party"

    def __init__(self, unit_of_work, access, party_type: str) -> None:
        super().__init__(unit_of_work, access)
        self.party_type = party_type

    def repository(self, uow: ErpUnitOfWork) -> PartyRepository:
        return uow.parties

    def matches(self, record: Party) -> bool:
        return record.party_type == self.party_type

    def build(self, principal: Principal, body: PartyInput, record_id: str) -> Party:
        return Party(
            id=record_id,
            organization_id=principal.organization_id,
            party_type=self.party_type,
            **body.model_dump(),
        )

    def list(
        self, principal: Principal, search: str | None = None, include_disabled: bool = False
    ) -> list[Party]:
        self.access.require(principal, "erp:read", self.resource)
        with self.unit_of_work() as uow:
            return uow.parties.list(
                principal.organization_id, self.party_type, search, include_disabled
            )

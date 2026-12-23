from typing import Annotated

from fastapi import APIRouter, Depends, Query

from eke_ops.api.dependencies import get_erp_services
from eke_ops.modules.erp.core import erp_http_errors
from eke_ops.modules.erp.erp_services import ErpServices
from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.users.controller import get_demo_principal

from .dto import PartyInput, PartyResponse
from .party_service import PartyService

PrincipalDep = Annotated[Principal, Depends(get_demo_principal)]
ErpDep = Annotated[ErpServices, Depends(get_erp_services)]


class PartyController(APIRouter):
    """Customers or suppliers; one instance per party type."""

    def __init__(self, path: str, service: str, tag: str) -> None:
        super().__init__(prefix=f"/erp/{path}", tags=[tag])
        self.service = service
        self.add_api_route("", self.list_parties, methods=["GET"])
        self.add_api_route("", self.create_party, methods=["POST"], status_code=201)
        self.add_api_route("/{party_id}", self.get_party, methods=["GET"])
        self.add_api_route("/{party_id}", self.update_party, methods=["PUT"])

    def _service(self, erp: ErpServices) -> PartyService:
        return getattr(erp, self.service)

    def list_parties(
        self,
        principal: PrincipalDep,
        erp: ErpDep,
        search: Annotated[str | None, Query(max_length=140)] = None,
        include_disabled: bool = False,
    ) -> list[PartyResponse]:
        with erp_http_errors():
            parties = self._service(erp).list(principal, search, include_disabled)
            return [PartyResponse.of(party) for party in parties]

    def create_party(self, body: PartyInput, principal: PrincipalDep, erp: ErpDep) -> PartyResponse:
        with erp_http_errors():
            return PartyResponse.of(self._service(erp).create(principal, body))

    def get_party(self, party_id: str, principal: PrincipalDep, erp: ErpDep) -> PartyResponse:
        with erp_http_errors():
            return PartyResponse.of(self._service(erp).get(principal, party_id))

    def update_party(
        self, party_id: str, body: PartyInput, principal: PrincipalDep, erp: ErpDep
    ) -> PartyResponse:
        with erp_http_errors():
            return PartyResponse.of(self._service(erp).update(principal, party_id, body))


customer_router = PartyController("customers", "customers", "ERP customers")
supplier_router = PartyController("suppliers", "suppliers", "ERP suppliers")

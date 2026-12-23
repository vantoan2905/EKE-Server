from typing import Annotated

from fastapi import APIRouter, Depends

from eke_ops.api.dependencies import get_erp_services
from eke_ops.modules.erp.core import erp_http_errors
from eke_ops.modules.erp.erp_services import ErpServices
from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.users.controller import get_demo_principal

from .dto import WarehouseInput, WarehouseResponse

PrincipalDep = Annotated[Principal, Depends(get_demo_principal)]
ErpDep = Annotated[ErpServices, Depends(get_erp_services)]


class WarehouseController(APIRouter):
    def __init__(self) -> None:
        super().__init__(prefix="/erp/warehouses", tags=["ERP setup"])
        self.add_api_route("", self.list_warehouses, methods=["GET"])
        self.add_api_route("", self.create_warehouse, methods=["POST"], status_code=201)
        self.add_api_route("/{warehouse_id}", self.update_warehouse, methods=["PUT"])

    def list_warehouses(
        self, principal: PrincipalDep, erp: ErpDep, company_id: str | None = None
    ) -> list[WarehouseResponse]:
        with erp_http_errors():
            return [WarehouseResponse.of(w) for w in erp.warehouses.list(principal, company_id)]

    def create_warehouse(
        self, body: WarehouseInput, principal: PrincipalDep, erp: ErpDep
    ) -> WarehouseResponse:
        with erp_http_errors():
            return WarehouseResponse.of(erp.warehouses.create(principal, body))

    def update_warehouse(
        self, warehouse_id: str, body: WarehouseInput, principal: PrincipalDep, erp: ErpDep
    ) -> WarehouseResponse:
        with erp_http_errors():
            return WarehouseResponse.of(erp.warehouses.update(principal, warehouse_id, body))


router = WarehouseController()

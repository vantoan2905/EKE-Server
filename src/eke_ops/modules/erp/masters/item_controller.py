from typing import Annotated

from fastapi import APIRouter, Depends, Query

from eke_ops.api.dependencies import get_erp_services
from eke_ops.modules.erp.core import erp_http_errors
from eke_ops.modules.erp.erp_services import ErpServices
from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.users.controller import get_demo_principal

from .dto import ItemInput, ItemResponse

PrincipalDep = Annotated[Principal, Depends(get_demo_principal)]
ErpDep = Annotated[ErpServices, Depends(get_erp_services)]


class ItemController(APIRouter):
    def __init__(self) -> None:
        super().__init__(prefix="/erp/items", tags=["ERP items"])
        self.add_api_route("", self.list_items, methods=["GET"])
        self.add_api_route("", self.create_item, methods=["POST"], status_code=201)
        self.add_api_route("/{item_id}", self.get_item, methods=["GET"])
        self.add_api_route("/{item_id}", self.update_item, methods=["PUT"])

    def list_items(
        self,
        principal: PrincipalDep,
        erp: ErpDep,
        search: Annotated[str | None, Query(max_length=140)] = None,
        include_disabled: bool = False,
    ) -> list[ItemResponse]:
        with erp_http_errors():
            items = erp.items.list(principal, search, include_disabled)
            return [ItemResponse.of(item) for item in items]

    def create_item(self, body: ItemInput, principal: PrincipalDep, erp: ErpDep) -> ItemResponse:
        with erp_http_errors():
            return ItemResponse.of(erp.items.create(principal, body))

    def get_item(self, item_id: str, principal: PrincipalDep, erp: ErpDep) -> ItemResponse:
        with erp_http_errors():
            return ItemResponse.of(erp.items.get(principal, item_id))

    def update_item(
        self, item_id: str, body: ItemInput, principal: PrincipalDep, erp: ErpDep
    ) -> ItemResponse:
        with erp_http_errors():
            return ItemResponse.of(erp.items.update(principal, item_id, body))


router = ItemController()

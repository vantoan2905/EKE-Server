from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request

from eke_ops.api.dependencies import get_services
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal
from eke_ops.modules.users.controller import get_demo_principal

from .graph_result import GraphResult
from .graph_service import GraphService


def get_graph_service(request: Request) -> GraphService:
    return get_services(request).graph


class GraphController(APIRouter):
    def __init__(self) -> None:
        super().__init__(prefix="/graph", tags=["Knowledge graph"])
        self.add_api_route("/explore", self.explore, methods=["GET"], response_model=GraphResult)

    def explore(
        self,
        principal: Annotated[Principal, Depends(get_demo_principal)],
        service: Annotated[GraphService, Depends(get_graph_service)],
        query: Annotated[str, Query(max_length=200)] = "",
        limit: Annotated[int, Query(ge=1, le=100)] = 60,
    ) -> GraphResult:
        try:
            return service.explore(principal, query, limit)
        except AuthorizationDenied as exc:
            raise HTTPException(403, "Graph access denied") from exc
        except (httpx.HTTPError, RuntimeError) as exc:
            raise HTTPException(503, "Graph projection unavailable") from exc


router = GraphController()

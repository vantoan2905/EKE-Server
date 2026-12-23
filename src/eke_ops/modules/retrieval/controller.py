"""Authorized search HTTP API."""

from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException

from eke_ops.api.dependencies import get_search_service
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal
from eke_ops.modules.knowledge.service.document_not_found import DocumentNotFound
from eke_ops.modules.users.controller import get_demo_principal

from .dto import SearchBody, SearchHitResponse, SearchResponse
from .ports import SearchRequest
from .retriever_unavailable import RetrieverUnavailable
from .service import SearchService

ServiceDep = Annotated[SearchService, Depends(get_search_service)]
PrincipalDep = Annotated[Principal, Depends(get_demo_principal)]


class SearchController(APIRouter):
    def __init__(self) -> None:
        super().__init__(tags=["Search"])
        self.add_api_route(
            "/search",
            self.search,
            methods=["POST"],
            response_model=SearchResponse,
            summary="Search authorized document chunks",
        )

    def search(
        self, body: SearchBody, principal: PrincipalDep, service: ServiceDep
    ) -> SearchResponse:
        """Return ranked chunks the signed-in identity may read, with stable citations.

        `retriever` selects keyword, dense or hybrid retrieval; the server default
        applies when it is omitted. Dense and hybrid require a configured vector
        index. Each hit's `metadata` names the retriever version and ranking details.
        """
        try:
            name, hits = service.search(
                principal,
                SearchRequest(principal, body.query, body.top_k, body.document_id, body.version_id),
                body.retriever,
            )
        except DocumentNotFound as exc:
            raise HTTPException(404, "Document or version not found") from exc
        except AuthorizationDenied as exc:
            raise HTTPException(403, "document search denied") from exc
        except RetrieverUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except (RuntimeError, httpx.HTTPError) as exc:
            raise HTTPException(503, "Search index unavailable") from exc
        return SearchResponse(retriever=name, hits=[SearchHitResponse.of(hit) for hit in hits])


router = SearchController()

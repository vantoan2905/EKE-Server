"""Authenticated chatbot HTTP API."""

from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException

from eke_ops.api.dependencies import get_chat_service
from eke_ops.modules.chatbot.dto import AskRequest, AskResponse
from eke_ops.modules.chatbot.service import ChatService
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal
from eke_ops.modules.knowledge.service.document_not_found import DocumentNotFound
from eke_ops.modules.users.controller import get_demo_principal

ServiceDep = Annotated[ChatService, Depends(get_chat_service)]
PrincipalDep = Annotated[Principal, Depends(get_demo_principal)]


class ChatController(APIRouter):
    def __init__(self) -> None:
        super().__init__(prefix="/chat", tags=["Chat"])
        self.add_api_route(
            "/ask",
            self.ask,
            methods=["POST"],
            response_model=AskResponse,
            summary="Answer from authorized documents",
        )

    def ask(self, body: AskRequest, principal: PrincipalDep, service: ServiceDep) -> AskResponse:
        """Search authorized document chunks and return cited extractive evidence.

        The current answer mode quotes retrieved chunks; no external model is called.
        An authenticated account must be linked to a document identity.
        """
        try:
            return service.ask(principal, body)
        except DocumentNotFound as exc:
            raise HTTPException(404, "Document or version not found") from exc
        except AuthorizationDenied as exc:
            raise HTTPException(status_code=403, detail="document search denied") from exc
        except (RuntimeError, httpx.HTTPError) as exc:
            raise HTTPException(503, "Local answer model unavailable") from exc


router = ChatController()

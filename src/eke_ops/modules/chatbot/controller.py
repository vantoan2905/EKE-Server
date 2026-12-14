"""Authenticated chatbot HTTP API."""
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException

from eke_ops.api.dependencies import get_chat_service
from eke_ops.modules.chatbot.service import ChatService

ServiceDep = Annotated[ChatService, Depends(get_chat_service)]
from eke_ops.modules.chatbot.dto import AskRequest, AskResponse
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal
from eke_ops.modules.users.controller import get_demo_principal

router = APIRouter(prefix="/chat", tags=["Chat"])
PrincipalDep = Annotated[Principal, Depends(get_demo_principal)]


@router.post("/ask", response_model=AskResponse, summary="Answer from authorized documents")
def ask(body: AskRequest, principal: PrincipalDep, service: ServiceDep) -> AskResponse:
    """Search authorized document chunks and return cited extractive evidence.

    The current answer mode quotes retrieved chunks; no external model is called.
    An authenticated account must be linked to a document identity.
    """
    try:
        return service.ask(principal, body)
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail="document search denied") from exc

"""Knowledge agent HTTP API."""

from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException

from eke_ops.api.dependencies import get_agent_service
from eke_ops.modules.chatbot.answer_model_unavailable import AnswerModelUnavailable
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal
from eke_ops.modules.retrieval.retriever_unavailable import RetrieverUnavailable
from eke_ops.modules.users.controller import get_demo_principal

from .dto import AgentAskRequest, AgentAskResponse
from .service import AgentService

ServiceDep = Annotated[AgentService, Depends(get_agent_service)]
PrincipalDep = Annotated[Principal, Depends(get_demo_principal)]


class AgentController(APIRouter):
    def __init__(self) -> None:
        super().__init__(prefix="/agent", tags=["Agent"])
        self.add_api_route(
            "/ask",
            self.ask,
            methods=["POST"],
            response_model=AgentAskResponse,
            summary="Answer with a bounded search agent",
        )

    def ask(
        self, body: AgentAskRequest, principal: PrincipalDep, service: ServiceDep
    ) -> AgentAskResponse:
        """Let an agent search and read authorized documents, then answer with citations.

        The agent may only call `search` and `read_document`, both as the signed-in
        identity, up to `max_tool_calls` times. It may cite only evidence those
        tools returned; an answer with no or unknown citations becomes an abstention.
        `terminated` explains why the run ended, and `steps` lists each tool call
        with the evidence labels it produced, without document text.
        """
        try:
            return service.ask(principal, body)
        except AuthorizationDenied as exc:
            raise HTTPException(403, "document search denied") from exc
        except (AnswerModelUnavailable, RetrieverUnavailable) as exc:
            raise HTTPException(503, str(exc)) from exc
        except (RuntimeError, httpx.HTTPError) as exc:
            raise HTTPException(503, "Agent model or index unavailable") from exc


router = AgentController()

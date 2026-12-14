"""Compose application services with the adapters used by the HTTP API."""
from functools import lru_cache

from eke_ops.core.config import settings
from eke_ops.modules.agents.rag import build_rag_graph
from eke_ops.modules.authentication import repository as accounts
from eke_ops.modules.authentication.service import AuthenticationService
from eke_ops.modules.chatbot.dto import AskRequest, AskResponse, Citation
from eke_ops.modules.chatbot.service import ChatService
from eke_ops.modules.identity.audit import record_decision
from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.knowledge.repository import open_repository
from eke_ops.modules.knowledge.service import DocumentService
from eke_ops.modules.ocr import sdk
from eke_ops.modules.ocr.service import ImageRecognitionService
from eke_ops.modules.retrieval.adapters.postgres import PostgresKeywordRetriever
from eke_ops.modules.users.repository import find_principal
from eke_ops.modules.users.service import IdentityService


def get_authentication_service() -> AuthenticationService:
    return AuthenticationService(
        accounts=accounts,
        demo_enabled_flag=settings.enable_demo_auth,
        reset_enabled_flag=settings.enable_demo_password_reset,
        demo_reset_url=settings.demo_reset_url,
        jwt_secret_key=settings.jwt_secret_key,
    )


def get_identity_service() -> IdentityService:
    return IdentityService(settings.enable_demo_auth, find_principal)


def get_document_service() -> DocumentService:
    return DocumentService(open_repository, record_decision)


@lru_cache(maxsize=1)
def get_chat_service() -> ChatService:
    graph = build_rag_graph(PostgresKeywordRetriever())

    def answer(principal: Principal, request: AskRequest) -> AskResponse:
        result = graph.invoke({"principal": principal, "question": request.question, "top_k": request.top_k})
        return AskResponse(
            answer=result["answer"],
            citations=[Citation(**document.metadata) for document in result["documents"]],
            answer_mode="extractive",
        )

    return ChatService(answer, record_decision)


def get_ocr_service() -> ImageRecognitionService:
    return ImageRecognitionService(sdk.recognize)

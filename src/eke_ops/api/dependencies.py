"""Wire one application's adapters and services into FastAPI dependencies."""

from functools import cached_property, partial
from pathlib import Path

from eke_sdk import ProviderUnavailableError, get_ocr_modes
from fastapi import HTTPException, Request
from sqlalchemy import Engine

from eke_ops.core.config import BACKEND_ENV_FILE, Settings
from eke_ops.infrastructure.auth.guard import SessionGuard
from eke_ops.infrastructure.auth.reset_delivery import DemoResetDelivery
from eke_ops.modules.authentication.repository import AccountRepository
from eke_ops.modules.authentication.service import AuthenticationService
from eke_ops.modules.chatbot.answer import ExtractiveAnswer
from eke_ops.modules.chatbot.service import ChatService
from eke_ops.modules.identity.audit import AuditRecorder
from eke_ops.modules.knowledge.repository import open_repository
from eke_ops.modules.knowledge.service import DocumentService
from eke_ops.modules.ocr.extraction import OCRExtractionService
from eke_ops.modules.ocr.image_store import OCRImageStore
from eke_ops.modules.ocr.sdk import OCRClient
from eke_ops.modules.ocr.service import (
    ImageRecognitionService,
    MarkdownService,
    get_markdown_engine,
)
from eke_ops.modules.retrieval.adapters.postgres import PostgresKeywordRetriever
from eke_ops.modules.users.repository import UserRepository
from eke_ops.modules.users.service import IdentityService


class ApplicationServices:
    """Share stateless adapters within one application and open sessions per operation."""

    def __init__(self, config: Settings, engine: Engine) -> None:
        self.config = config
        self.engine = engine
        self.accounts = AccountRepository(engine)
        self.users = UserRepository(engine)
        self.audit = AuditRecorder(engine)
        self.guard = SessionGuard(config, self.accounts.find_session)
        self.documents = DocumentService(
            partial(open_repository, engine), self.audit.record_decision
        )
        self.ocr = ImageRecognitionService(OCRClient(config.ocr_language).recognize)
        self.ocr_images = OCRImageStore(engine)
        self.ocr_extraction = (
            OCRExtractionService(config.ocr_slm_base_url, config.ocr_slm_model)
            if config.ocr_slm_base_url and config.ocr_slm_model
            else None
        )

    def authentication(self) -> AuthenticationService:
        delivery = None
        if self.config.enable_demo_password_reset and self.config.demo_reset_directory:
            directory = BACKEND_ENV_FILE.parent / Path(self.config.demo_reset_directory)
            delivery = DemoResetDelivery(directory).deliver
        return AuthenticationService(
            accounts=self.accounts,
            demo_enabled_flag=self.config.enable_demo_auth,
            reset_enabled_flag=self.config.enable_demo_password_reset,
            demo_reset_url=self.config.demo_reset_url,
            jwt_secret_key=self.config.jwt_secret_key,
            deliver_reset=delivery,
        )

    @cached_property
    def chat(self) -> ChatService:
        return ChatService(
            ExtractiveAnswer(PostgresKeywordRetriever(self.engine)), self.audit.record_decision
        )

    def markdown(self, engine: str | None = None) -> MarkdownService:
        mode = engine if engine is not None else self.config.ocr_markdown_engine
        return MarkdownService(
            get_markdown_engine(mode, self.config.ocr_language), save_images=self.ocr_images.save
        )


def get_services(request: Request) -> ApplicationServices:
    return request.app.state.services


def get_authentication_service(request: Request) -> AuthenticationService:
    return get_services(request).authentication()


def get_identity_service(request: Request) -> IdentityService:
    services = get_services(request)
    return IdentityService(services.config.enable_demo_auth, services.users.find_principal)


def get_document_service(request: Request) -> DocumentService:
    return get_services(request).documents


def get_chat_service(request: Request) -> ChatService:
    return get_services(request).chat


def get_ocr_service(request: Request) -> ImageRecognitionService:
    return get_services(request).ocr


def get_ocr_extraction_service(request: Request) -> OCRExtractionService:
    service = get_services(request).ocr_extraction
    if service is None:
        raise HTTPException(status_code=503, detail="SLM extraction is disabled")
    return service


def get_markdown_service(request: Request, engine: str | None = None) -> MarkdownService:
    if engine is not None and all(mode.name != engine for mode in get_ocr_modes().modes):
        raise HTTPException(status_code=422, detail="unknown OCR engine")
    try:
        return get_services(request).markdown(engine)
    except ProviderUnavailableError as exc:
        raise HTTPException(status_code=503, detail="OCR engine unavailable") from exc

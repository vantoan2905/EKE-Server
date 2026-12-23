"""Wire one application's adapters and services into FastAPI dependencies."""

import logging
from contextlib import contextmanager
from functools import cached_property, partial
from pathlib import Path

from eke_sdk import ProviderUnavailableError, get_ocr_modes
from fastapi import HTTPException, Request
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from eke_ops.core.config import BACKEND_ENV_FILE, Settings
from eke_ops.infrastructure.auth.guard import SessionGuard
from eke_ops.infrastructure.auth.reset_delivery import DemoResetDelivery
from eke_ops.infrastructure.inference.local_chat_model import LocalChatModel
from eke_ops.infrastructure.inference.openai_chat_model import OpenAIChatModel
from eke_ops.modules.agents.knowledge import (
    PROMPT_VERSION as AGENT_PROMPT_VERSION,
)
from eke_ops.modules.agents.knowledge import (
    ChatModelPlanner,
    HeuristicPlanner,
    KnowledgeAgent,
)
from eke_ops.modules.agents.rag.generation import RAG_PROMPT_VERSION, chat_model_generator
from eke_ops.modules.agents.service import AgentService
from eke_ops.modules.authentication.repository import AccountRepository
from eke_ops.modules.authentication.service import AuthenticationService
from eke_ops.modules.chatbot.answer import ExtractiveAnswer
from eke_ops.modules.chatbot.answer_model_unavailable import AnswerModelUnavailable
from eke_ops.modules.chatbot.service import ChatService
from eke_ops.modules.erp import ErpServices
from eke_ops.modules.experiments import ExperimentRunner, ExperimentService
from eke_ops.modules.experiments.code_version import code_version
from eke_ops.modules.experiments.readable_chunks import ReadableChunks
from eke_ops.modules.experiments.repository import ExperimentRepository
from eke_ops.modules.identity.audit import AuditRecorder
from eke_ops.modules.knowledge.graph.graph_service import GraphService
from eke_ops.modules.knowledge.graph.neo4j_adapter import Neo4jGraphAdapter
from eke_ops.modules.knowledge.library_repository import LibraryRepository
from eke_ops.modules.knowledge.repository import open_repository
from eke_ops.modules.knowledge.service import DocumentService
from eke_ops.modules.knowledge.service.document_access_service import DocumentAccessService
from eke_ops.modules.knowledge.service.document_ingestion_service import DocumentIngestionService
from eke_ops.modules.knowledge.service.document_not_found import DocumentNotFound
from eke_ops.modules.knowledge.service.document_version_service import DocumentVersionService
from eke_ops.modules.knowledge.service.library_service import LibraryService
from eke_ops.modules.observability import Tracer, TraceRepository, TraceService
from eke_ops.modules.ocr.extraction import OCRExtractionService
from eke_ops.modules.ocr.image_store import OCRImageStore
from eke_ops.modules.ocr.ocr_run_store import OCRRunStore
from eke_ops.modules.ocr.sdk import OCRClient
from eke_ops.modules.ocr.service import (
    ImageRecognitionService,
    MarkdownService,
    get_markdown_engine,
)
from eke_ops.modules.retrieval.adapters.authorized_scope import (
    load_authorized_hits,
    read_document_hits,
)
from eke_ops.modules.retrieval.adapters.dense import DenseRetriever
from eke_ops.modules.retrieval.adapters.hybrid import HybridRetriever
from eke_ops.modules.retrieval.adapters.postgres import PostgresKeywordRetriever
from eke_ops.modules.retrieval.adapters.qdrant_index import QdrantIndex
from eke_ops.modules.retrieval.embedders import create_embedder
from eke_ops.modules.retrieval.indexer import ChunkIndexer
from eke_ops.modules.retrieval.ports import Retriever
from eke_ops.modules.retrieval.retriever_unavailable import RetrieverUnavailable
from eke_ops.modules.retrieval.service import SearchService
from eke_ops.modules.users.membership_repository import MembershipRepository
from eke_ops.modules.users.repository import UserRepository
from eke_ops.modules.users.service import IdentityService
from eke_ops.modules.users.service.membership_service import MembershipService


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
        self.document_access = DocumentAccessService(
            partial(open_repository, engine), self.audit.record_decision, self.document_changed
        )
        self.memberships = MembershipService(self.open_memberships, self.audit.record_decision)
        self.ocr = ImageRecognitionService(OCRClient(config.ocr_language).recognize)
        self.ocr_images = OCRImageStore(engine)
        self.ocr_runs = OCRRunStore(engine)
        self.ocr_extraction = (
            OCRExtractionService(config.ocr_slm_base_url, config.ocr_slm_model)
            if config.ocr_slm_base_url and config.ocr_slm_model
            else None
        )
        self.library = LibraryService(
            self.open_library,
            self.audit.record_decision,
            config.ocr_markdown_engine,
            self.ocr_runs,
            self.document_changed,
        )
        self.versions = DocumentVersionService(
            self.open_library,
            self.audit.record_decision,
            config.ocr_markdown_engine,
            self.document_changed,
        )
        graph_projection = (
            Neo4jGraphAdapter(config.neo4j_url, config.neo4j_user, config.neo4j_password)
            if config.neo4j_url
            else None
        )
        self.graph = GraphService(self.open_library, self.audit.record_decision, graph_projection)
        self.ingestion = DocumentIngestionService(
            self.open_library,
            self.users.find_linked_principal,
            config.ocr_language,
            self.ocr_extraction,
        )

    @contextmanager
    def open_memberships(self):
        with Session(self.engine) as session, session.begin():
            yield MembershipRepository(session)

    @contextmanager
    def open_library(self):
        with Session(self.engine) as session, session.begin():
            yield LibraryRepository(session)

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

    @property
    def dense_enabled(self) -> bool:
        return bool(self.config.qdrant_url)

    @cached_property
    def embedder(self):
        return create_embedder(
            self.config.embedding_provider,
            self.config.embedding_model,
            api_key=self.config.openai_api_key,
            cache_dir=self.config.embedding_cache_dir,
        )

    @cached_property
    def vector_index(self) -> QdrantIndex:
        return QdrantIndex(
            self.config.qdrant_url,
            self.embedder.name,
            self.embedder.dimension,
            api_key=self.config.qdrant_api_key,
            prefix=self.config.qdrant_collection_prefix,
        )

    @cached_property
    def indexer(self) -> ChunkIndexer:
        return ChunkIndexer(self.engine, self.embedder, self.vector_index)

    @cached_property
    def retrievers(self) -> dict[str, Retriever]:
        keyword = PostgresKeywordRetriever(self.engine)
        if not self.dense_enabled:
            return {"keyword": keyword}
        dense = DenseRetriever(
            self.embedder,
            self.vector_index,
            partial(load_authorized_hits, self.engine),
            keyword,
            min_score=self.config.dense_min_score,
        )
        return {"keyword": keyword, "dense": dense, "hybrid": HybridRetriever(keyword, dense)}

    def configured_retriever(self, name: str, options: dict | None = None) -> Retriever:
        retriever = self.retrievers[name]
        min_score = (options or {}).get("dense_min_score")
        if min_score is not None and name in {"dense", "hybrid"}:
            return retriever.with_min_score(float(min_score))
        return retriever

    def document_changed(self, document_id: str) -> None:
        """Resync the vector index after a commit; failures leave it for a rebuild."""
        if not self.dense_enabled:
            return
        try:
            self.indexer.sync_document(document_id)
        except Exception as exc:
            logging.getLogger(__name__).warning(
                "Vector index sync failed for a document (%s); run eke-ops-index",
                type(exc).__name__,
            )

    @cached_property
    def search(self) -> SearchService:
        return SearchService(
            lambda: self.retrievers,
            self.config.search_default_retriever,
            self.audit.record_decision,
            self.tracer,
        )

    @cached_property
    def trace_store(self) -> TraceRepository:
        return TraceRepository(self.engine)

    @cached_property
    def tracer(self) -> Tracer:
        return Tracer(self.trace_store.save)

    @cached_property
    def erp(self) -> ErpServices:
        return ErpServices.create(self.engine, self.audit.record_decision)

    @cached_property
    def traces(self) -> TraceService:
        return TraceService(
            self.trace_store, ReadableChunks(self.engine), self.audit.record_decision
        )

    @cached_property
    def slm_model(self) -> LocalChatModel | None:
        if not self.ocr_extraction:
            return None
        return LocalChatModel(
            base_url=self.config.ocr_slm_base_url, model=self.config.ocr_slm_model
        )

    @cached_property
    def openai_model(self) -> OpenAIChatModel | None:
        if not (self.config.openai_api_key and self.config.openai_model):
            return None
        return OpenAIChatModel(
            api_key=self.config.openai_api_key,
            model=self.config.openai_model,
            reasoning_effort=self.config.openai_reasoning_effort,
        )

    @cached_property
    def slm_generator(self):
        return chat_model_generator(self.slm_model) if self.slm_model else None

    @cached_property
    def openai_generator(self):
        return chat_model_generator(self.openai_model) if self.openai_model else None

    def answerer(self, retriever, mode: str | None = None) -> ExtractiveAnswer:
        """Answer over `retriever` with the generators configured for this application."""
        return ExtractiveAnswer(
            retriever,
            self.slm_generator,
            openai_generator=self.openai_generator,
            default_mode=mode or self.config.chat_default_mode,
        )

    def _model(self, mode: str):
        return {"openai": self.openai_model, "slm": self.slm_model}.get(mode)

    def read_hits(self, principal, document_id: str):
        """Agent tool: read a document's current chunks as the principal, with audit."""
        try:
            hits = read_document_hits(self.engine, principal, document_id)
        except DocumentNotFound:
            self.audit.record_decision(
                principal, "document:read", "document", document_id, False, "not_found"
            )
            raise
        self.audit.record_decision(
            principal, "document:read", "document", document_id, True, "agent"
        )
        return hits

    def knowledge_agent(
        self, retriever, planner: str, max_tool_calls: int = 4, read_hits=None
    ) -> KnowledgeAgent | None:
        """Build an agent; None when the requested planner model is not configured."""
        if planner in {"heuristic", "extractive"}:
            selected, name = HeuristicPlanner(), HeuristicPlanner.name
        else:
            model = self._model(planner)
            if model is None:
                return None
            selected = ChatModelPlanner(model, f"{planner}:{model.model}")
            name = selected.name
        return KnowledgeAgent(
            retriever, read_hits or self.read_hits, selected, name, max_tool_calls
        )

    def describe_answerer(self, options: dict) -> dict:
        """Record the pipeline, model and prompt version a configuration uses."""
        mode = options.get("answer_mode", "extractive")
        model = self._model(mode)
        if options.get("pipeline") == "agent":
            return {
                "pipeline": "agent",
                "planner": HeuristicPlanner.name if model is None else mode,
                "model": getattr(model, "model", None),
                "prompt_version": None if model is None else AGENT_PROMPT_VERSION,
                "max_tool_calls": options.get("max_tool_calls", 4),
            }
        return {
            "pipeline": "rag",
            "mode": mode,
            "model": getattr(model, "model", None) if mode != "extractive" else None,
            "prompt_version": "extractive" if mode == "extractive" else RAG_PROMPT_VERSION,
        }

    def experiment_answerer(self, retriever, options: dict):
        if options.get("pipeline") != "agent":
            return self.answerer(retriever, options.get("answer_mode", "extractive"))
        mode = options.get("answer_mode", "extractive")

        def read(principal, document_id):
            return retriever.record(self.read_hits(principal, document_id))

        agent = self.knowledge_agent(retriever, mode, options.get("max_tool_calls", 4), read)
        if agent is None:
            raise AnswerModelUnavailable(f"{mode} planner is not configured")
        return agent

    @cached_property
    def agent(self) -> AgentService:
        def build(retriever: str | None, planner: str, max_tool_calls: int):
            name = retriever or self.config.search_default_retriever
            if name not in self.retrievers:
                raise RetrieverUnavailable(f"{name} retrieval is not configured")
            return self.knowledge_agent(self.retrievers[name], planner, max_tool_calls)

        return AgentService(build, self.audit.record_decision, self.chat.verify, self.tracer)

    @cached_property
    def chat(self) -> ChatService:
        checker = PostgresKeywordRetriever(self.engine)
        retriever = self.retrievers[self.config.search_default_retriever]

        def verify(principal, response) -> bool:
            current = self.users.find_principal(principal.user_id)
            return bool(current and checker.validate_citations(current, response.citations))

        return ChatService(
            self.answerer(retriever), self.audit.record_decision, verify, self.tracer
        )

    @cached_property
    def experiments(self) -> ExperimentService:
        store = ExperimentRepository(self.engine)
        readable = ReadableChunks(self.engine)
        runner = ExperimentRunner(
            store,
            self.users.find_principal,
            readable,
            # Built lazily so a run loads the embedding model only when it needs it.
            {
                name: partial(self.configured_retriever, name)
                for name in (("keyword", "dense", "hybrid") if self.dense_enabled else ("keyword",))
            },
            self.experiment_answerer,
            code_version,
            describe_answerer=self.describe_answerer,
            prices=self.config.model_prices,
        )
        return ExperimentService(
            store, runner, self.audit.record_decision, self.users.find_principal, readable
        )

    def markdown(self, engine: str | None = None) -> MarkdownService:
        mode = engine if engine is not None else self.config.ocr_markdown_engine
        return MarkdownService(
            get_markdown_engine(mode, self.config.ocr_language),
            save_images=self.ocr_images.save,
            save_run=self.ocr_runs.save,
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


def get_document_access_service(request: Request) -> DocumentAccessService:
    return get_services(request).document_access


def get_membership_service(request: Request) -> MembershipService:
    return get_services(request).memberships


def get_library_service(request: Request) -> LibraryService:
    return get_services(request).library


def get_version_service(request: Request) -> DocumentVersionService:
    return get_services(request).versions


def get_chat_service(request: Request) -> ChatService:
    return get_services(request).chat


def get_agent_service(request: Request) -> AgentService:
    return get_services(request).agent


def get_search_service(request: Request) -> SearchService:
    return get_services(request).search


def get_experiment_service(request: Request) -> ExperimentService:
    return get_services(request).experiments


def get_erp_services(request: Request) -> ErpServices:
    return get_services(request).erp


def get_trace_service(request: Request) -> TraceService:
    return get_services(request).traces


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

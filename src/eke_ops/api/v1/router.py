"""Compose version 1 module controllers."""

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import literal, select
from sqlalchemy.exc import SQLAlchemyError

from eke_ops.api.dependencies import get_services
from eke_ops.api.dto import HealthResponse
from eke_ops.infrastructure.auth.guard import public
from eke_ops.modules.agents.controller import router as agent_router
from eke_ops.modules.authentication.controller import router as authentication_router
from eke_ops.modules.chatbot.controller import router as chatbot_router
from eke_ops.modules.erp.masters.item_controller import router as erp_item_router
from eke_ops.modules.erp.masters.party_controller import customer_router, supplier_router
from eke_ops.modules.erp.masters.warehouse_controller import router as erp_warehouse_router
from eke_ops.modules.erp.reports.report_controller import router as erp_report_router
from eke_ops.modules.erp.setup.company_controller import router as erp_company_router
from eke_ops.modules.erp.transactions.document_controller import router as erp_document_router
from eke_ops.modules.experiments.controller import router as experiments_router
from eke_ops.modules.knowledge.access_controller import router as document_access_router
from eke_ops.modules.knowledge.controller import router as knowledge_router
from eke_ops.modules.knowledge.graph.controller import router as graph_router
from eke_ops.modules.knowledge.library_controller import router as library_router
from eke_ops.modules.knowledge.version_controller import router as version_router
from eke_ops.modules.observability.controller import router as observability_router
from eke_ops.modules.ocr.controller import router as ocr_router
from eke_ops.modules.retrieval.controller import router as search_router
from eke_ops.modules.users.membership_controller import router as membership_router

router = APIRouter()
router.include_router(authentication_router)
router.include_router(knowledge_router)
router.include_router(document_access_router)
router.include_router(library_router)
router.include_router(version_router)
router.include_router(graph_router)
router.include_router(membership_router)
router.include_router(ocr_router)
router.include_router(chatbot_router)
router.include_router(agent_router)
router.include_router(search_router)
router.include_router(experiments_router)
router.include_router(observability_router)
for erp_router in (
    erp_company_router,
    customer_router,
    supplier_router,
    erp_item_router,
    erp_warehouse_router,
    erp_document_router,
    erp_report_router,
):
    router.include_router(erp_router)


@router.get(
    "/health",
    tags=["System"],
    summary="Check API and database health",
    response_model=HealthResponse,
    responses={503: {"description": "PostgreSQL is unavailable"}},
)
@public
def health(request: Request) -> HealthResponse:
    """Check whether the API can execute a query against PostgreSQL.

    Returns 503 when the database cannot be reached or the query fails.
    This public endpoint does not validate application data or migrations.
    """
    try:
        with get_services(request).engine.connect() as connection:
            connection.execute(select(literal(1)))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="database unavailable") from exc
    return HealthResponse(status="ok", database="ok")

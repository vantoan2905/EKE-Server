"""FastAPI application with isolated service dependencies and versioned routes."""

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.routing import APIRoute
from sqlalchemy import Engine
from starlette.routing import BaseRoute

from eke_ops.api.authorization import authorize_request
from eke_ops.api.dependencies import ApplicationServices
from eke_ops.api.v1.router import router as v1_router
from eke_ops.core.config import Settings, settings
from eke_ops.infrastructure.auth.guard import is_public, public
from eke_ops.infrastructure.database.session import create_database


@public
def swagger_home() -> RedirectResponse:
    """Open the interactive API documentation from the root URL."""
    return RedirectResponse(url="/docs")


async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Keep submitted credentials and document contents out of validation messages."""
    errors = [{k: error[k] for k in ("type", "loc", "msg") if k in error} for error in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": errors})


class EkeApplication(FastAPI):
    def __init__(self, config: Settings, engine: Engine | None = None) -> None:
        super().__init__(
            dependencies=[Depends(authorize_request)],
            title="EKE Ops API",
            description=(
                "Enterprise Knowledge EvalOps API. Document reads use a server-assigned "
                "demo identity and enforce organization, workspace, department, "
                "project, and classification rules. Set ENABLE_DEMO_AUTH=true for local use."
            ),
            version="0.1.0",
            swagger_ui_parameters={
                "docExpansion": "list",
                "displayRequestDuration": True,
                "filter": True,
            },
            lifespan=self._lifespan,
        )
        self._owns_engine = engine is None
        self.state.services = ApplicationServices(
            config, engine if engine is not None else create_database(config.database_url)
        )
        self.add_exception_handler(RequestValidationError, validation_error)
        self.include_router(v1_router, prefix="/api/v1")
        self.include_router(v1_router, include_in_schema=False)
        self.add_api_route("/", swagger_home, methods=["GET"], include_in_schema=False)
        if config.origins:
            self.add_middleware(
                CORSMiddleware,
                allow_origins=config.origins,
                allow_credentials=False,
                allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
                allow_headers=["Authorization", "Content-Type"],
            )

    @asynccontextmanager
    async def _lifespan(self, app: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            if self._owns_engine:
                self.state.services.engine.dispose()

    def openapi(self) -> dict[str, Any]:
        if self.openapi_schema is None:
            schema = super().openapi()
            self._mark_public(schema["paths"], self.routes)
        return self.openapi_schema

    def _mark_public(
        self, paths: dict[str, Any], routes: Sequence[BaseRoute], prefix: str = ""
    ) -> None:
        for route in routes:
            if isinstance(route, APIRoute) and is_public(route.endpoint):
                operations = paths.get(prefix + route.path_format, {})
                for method in route.methods:
                    operations.get(method.lower(), {}).pop("security", None)
            elif hasattr(route, "original_router"):
                self._mark_public(
                    paths, route.original_router.routes, prefix + route.include_context.prefix
                )


app = EkeApplication(settings)

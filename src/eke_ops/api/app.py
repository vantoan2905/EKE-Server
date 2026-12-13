"""HTTP application and API version registration."""
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.responses import RedirectResponse
from fastapi.routing import APIRoute

from eke_ops.api.v1.router import router as v1_router
from eke_ops.core.config import settings
from eke_ops.infrastructure.auth.guard import authenticate, public

app = FastAPI(
    dependencies=[Depends(authenticate)],
    title="EKE Ops API",
    description=(
        "Enterprise Knowledge EvalOps API. Document reads use a server-assigned "
        "demo identity and enforce organization, workspace, department, "
        "project, and classification rules. Set ENABLE_DEMO_AUTH=true for local use."
    ),
    version="0.1.0",
    swagger_ui_parameters={"docExpansion": "list", "displayRequestDuration": True, "filter": True},
)
app.include_router(v1_router, prefix="/api/v1")
# Existing clients keep working while they migrate to the versioned API.
app.include_router(v1_router, include_in_schema=False)
origins = [origin.strip() for origin in settings.cors_allowed_origins.split(",") if origin.strip()]
if origins:
    app.add_middleware(
        CORSMiddleware, allow_origins=origins, allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )


def custom_openapi() -> dict:
    if not app.openapi_schema:
        schema = get_openapi(title=app.title, version=app.version, description=app.description, routes=app.routes)
        def mark_public(routes, prefix=""):
            for route in routes:
                if isinstance(route, APIRoute) and getattr(route.endpoint, "__public__", False):
                    for method in route.methods:
                        operation = schema.get("paths", {}).get(prefix + route.path_format, {}).get(method.lower())
                        if operation is not None:
                            operation.pop("security", None)
                elif hasattr(route, "original_router"):
                    mark_public(route.original_router.routes, prefix + route.include_context.prefix)
        mark_public(app.routes)
        app.openapi_schema = schema
    return app.openapi_schema


app.openapi = custom_openapi


@app.get("/", include_in_schema=False)
@public
def swagger_home() -> RedirectResponse:
    """Open the interactive API documentation from the root URL."""
    return RedirectResponse(url="/docs")

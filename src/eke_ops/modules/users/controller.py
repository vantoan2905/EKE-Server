"""HTTP dependency for resolving authenticated document identities."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request

from eke_ops.api.dependencies import get_identity_service
from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.users.service import IdentityError, IdentityService

ServiceDep = Annotated[IdentityService, Depends(get_identity_service)]


def get_demo_principal(request: Request, service: ServiceDep) -> Principal:
    principal = getattr(request.state, "principal", None)
    if principal is not None:
        return principal
    try:
        principal = service.resolve_principal(request.state.account)
    except IdentityError as exc:
        errors = {
            "not_configured": (503, "authentication is not configured"),
            "unlinked": (403, "account has no document identity"),
            "unknown": (403, "unknown document identity"),
        }
        status, detail = errors[exc.code]
        raise HTTPException(status_code=status, detail=detail) from exc
    request.state.principal = principal
    return principal

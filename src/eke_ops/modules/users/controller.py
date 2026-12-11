"""HTTP dependency for resolving authenticated document identities."""
from fastapi import HTTPException, Request

from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.users import service


def get_demo_principal(request: Request) -> Principal:
    try:
        return service.resolve_principal(request.state.account)
    except service.IdentityError as exc:
        errors = {
            "not_configured": (503, "authentication is not configured"),
            "unlinked": (403, "account has no document identity"),
            "unknown": (403, "unknown document identity"),
        }
        status, detail = errors[exc.code]
        raise HTTPException(status_code=status, detail=detail) from exc

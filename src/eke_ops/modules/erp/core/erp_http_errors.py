from contextlib import contextmanager

from fastapi import HTTPException

from eke_ops.modules.identity.policy import AuthorizationDenied

from .erp_not_found import ErpNotFound
from .erp_state_error import ErpStateError
from .erp_validation_error import ErpValidationError


@contextmanager
def erp_http_errors():
    """Map ERP errors to HTTP responses; records of other tenants look missing."""
    try:
        yield
    except ErpNotFound as exc:
        raise HTTPException(404, str(exc) or "Not found") from exc
    except AuthorizationDenied as exc:
        raise HTTPException(403, "ERP operation denied") from exc
    except ErpStateError as exc:
        raise HTTPException(409, str(exc)) from exc
    except ErpValidationError as exc:
        raise HTTPException(422, str(exc)) from exc

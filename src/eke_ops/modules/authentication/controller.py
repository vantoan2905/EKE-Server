"""HTTP controller for demo authentication."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request

from eke_ops.modules.authentication.dto import AccountResponse, Credentials, ForgotPassword, LoginResponse, MessageResponse, Registration, ResetPassword
from eke_ops.infrastructure.auth.guard import public
from eke_ops.api.dependencies import get_authentication_service
from eke_ops.modules.authentication.service import AuthenticationService, AuthenticationError

ServiceDep = Annotated[AuthenticationService, Depends(get_authentication_service)]

router = APIRouter(prefix="/auth", tags=["Demo authentication"])

_ERRORS = {
    "invalid_email": (422, "invalid email"),
    "display_name_required": (422, "display name required"),
    "demo_disabled": (503, "demo authentication is disabled"),
    "reset_disabled": (503, "demo password reset is disabled"),
    "reset_url_missing": (503, "demo reset URL is not configured"),
    "jwt_secret_missing": (503, "JWT secret is not configured"),
    "invalid_reset": (400, "invalid or expired reset link"),
    "email_taken": (409, "email already registered"),
    "invalid_credentials": (401, "invalid email or password"),
}


def _call(function, *args):
    try:
        return function(*args)
    except AuthenticationError as exc:
        status, detail = _ERRORS[exc.code]
        raise HTTPException(status_code=status, detail=detail) from exc


def require_demo(service: ServiceDep) -> None:
    _call(service.demo_enabled)


def require_reset(service: ServiceDep) -> None:
    _call(service.reset_enabled)


@router.post("/forgot-password", status_code=202, dependencies=[Depends(require_reset)], response_model=MessageResponse)
@public
def forgot_password(body: ForgotPassword, service: ServiceDep) -> MessageResponse:
    """Request a demo password-reset link for an email address.

    The response is identical whether or not the account exists. When enabled,
    a link for an existing account is written to the API logs, not emailed.
    Requesting another link replaces the previous one.
    """
    return _call(service.forgot_password, body)


@router.post("/reset-password", dependencies=[Depends(require_reset)], response_model=MessageResponse)
@public
def reset_password(body: ResetPassword, service: ServiceDep) -> MessageResponse:
    """Change a password using a valid, unexpired, single-use reset token.

    A successful reset invalidates the account's existing sessions. Invalid,
    expired, or already-used tokens receive a 400 response.
    """
    return _call(service.reset_password, body)


@router.post("/register", status_code=201, dependencies=[Depends(require_demo)], response_model=AccountResponse)
@public
def register(body: Registration, service: ServiceDep) -> AccountResponse:
    """Create a local demo account and return its public profile.

    Email addresses are normalized; an existing email returns 409. Registration
    does not assign a document identity or grant access to documents.
    """
    return _call(service.register, body)


@router.post("/login", dependencies=[Depends(require_demo)], response_model=LoginResponse)
@public
def login(body: Credentials, service: ServiceDep) -> LoginResponse:
    """Authenticate a demo account and issue an eight-hour bearer token.

    Invalid credentials return 401. Send the token in the Authorization header
    to call protected endpoints.
    """
    return _call(service.login, body)


@router.get("/me", dependencies=[Depends(require_demo)], response_model=AccountResponse)
def me(request: Request) -> AccountResponse:
    """Return the profile belonging to the current authenticated session."""
    account = request.state.account
    return AccountResponse(id=account.id, email=account.email, display_name=account.display_name)


@router.post("/logout", status_code=204, dependencies=[Depends(require_demo)])
def logout(request: Request, service: ServiceDep) -> None:
    """Revoke the current bearer-token session and return 204 without a body."""
    service.logout(request.state.token_hash)

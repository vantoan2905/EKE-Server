"""HTTP controller for demo authentication."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request

from eke_ops.api.dependencies import get_authentication_service
from eke_ops.infrastructure.auth.guard import public
from eke_ops.modules.authentication.dto import (
    AccountResponse,
    Credentials,
    ForgotPassword,
    LoginResponse,
    MessageResponse,
    Registration,
    ResetPassword,
)
from eke_ops.modules.authentication.service import (
    AuthenticationError,
    AuthenticationService,
)

ServiceDep = Annotated[AuthenticationService, Depends(get_authentication_service)]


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


def _call[T, **P](function: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> T:
    try:
        return function(*args, **kwargs)
    except AuthenticationError as exc:
        status, detail = _ERRORS[exc.code]
        raise HTTPException(status_code=status, detail=detail) from exc


def require_demo(service: ServiceDep) -> None:
    _call(service.demo_enabled)


def require_reset(service: ServiceDep) -> None:
    _call(service.reset_enabled)


class AuthenticationController(APIRouter):
    def __init__(self) -> None:
        super().__init__(prefix="/auth", tags=["Demo authentication"])
        self.add_api_route(
            "/forgot-password",
            self.forgot_password,
            methods=["POST"],
            status_code=202,
            dependencies=[Depends(require_reset)],
            response_model=MessageResponse,
        )
        self.add_api_route(
            "/reset-password",
            self.reset_password,
            methods=["POST"],
            dependencies=[Depends(require_reset)],
            response_model=MessageResponse,
        )
        self.add_api_route(
            "/register",
            self.register,
            methods=["POST"],
            status_code=201,
            dependencies=[Depends(require_demo)],
            response_model=AccountResponse,
        )
        self.add_api_route(
            "/login",
            self.login,
            methods=["POST"],
            dependencies=[Depends(require_demo)],
            response_model=LoginResponse,
        )
        self.add_api_route(
            "/me",
            self.me,
            methods=["GET"],
            dependencies=[Depends(require_demo)],
            response_model=AccountResponse,
        )
        self.add_api_route(
            "/logout",
            self.logout,
            methods=["POST"],
            status_code=204,
            dependencies=[Depends(require_demo)],
        )

    @public
    def forgot_password(self, body: ForgotPassword, service: ServiceDep) -> MessageResponse:
        """Request a demo password-reset link for an email address.

        The response is identical whether or not the account exists. When enabled,
        a local developer can read the link in the private demo reset directory.
        Requesting another link replaces the previous one.
        """
        return _call(service.forgot_password, body)

    @public
    def reset_password(self, body: ResetPassword, service: ServiceDep) -> MessageResponse:
        """Change a password using a valid, unexpired, single-use reset token.

        A successful reset invalidates the account's existing sessions. Invalid,
        expired, or already-used tokens receive a 400 response.
        """
        return _call(service.reset_password, body)

    @public
    def register(self, body: Registration, service: ServiceDep) -> AccountResponse:
        """Create a local demo account and return its public profile.

        Email addresses are normalized; an existing email returns 409. Registration
        does not assign a document identity or grant access to documents.
        """
        return _call(service.register, body)

    @public
    def login(self, body: Credentials, service: ServiceDep) -> LoginResponse:
        """Authenticate a demo account and issue an eight-hour bearer token.

        Invalid credentials return 401. Send the token in the Authorization header
        to call protected endpoints.
        """
        return _call(service.login, body)

    def me(self, request: Request) -> AccountResponse:
        """Return the profile belonging to the current authenticated session."""
        account = request.state.account
        return AccountResponse(
            id=account.id, email=account.email, display_name=account.display_name
        )

    def logout(self, request: Request, service: ServiceDep) -> None:
        """Revoke the current bearer-token session and return 204 without a body."""
        service.logout(request.state.token_hash)


router = AuthenticationController()

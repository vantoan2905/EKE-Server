"""JWT authentication for all routes except those explicitly marked public."""

from collections.abc import Callable
from hashlib import sha256
from typing import Annotated

import jwt
from fastapi import HTTPException, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from eke_ops.core.config import Settings
from eke_ops.modules.identity.dto import AuthenticatedAccount

bearer = HTTPBearer(auto_error=False)


def public[F: Callable](endpoint: F) -> F:
    """Mark a route as public before registering it with FastAPI."""
    endpoint.__public__ = True
    return endpoint


def is_public(endpoint: object) -> bool:
    return getattr(endpoint, "__public__", False) is True


def unauthorized(detail: str) -> HTTPException:
    return HTTPException(status_code=401, detail=detail, headers={"WWW-Authenticate": "Bearer"})


class SessionGuard:
    def __init__(
        self, config: Settings, find_session: Callable[[str, str], AuthenticatedAccount | None]
    ) -> None:
        self.config = config
        self.find_session = find_session

    def verify(self, token: str) -> tuple[AuthenticatedAccount, str]:
        key = self.config.jwt_secret_key
        if len(key.encode()) < 32:
            raise HTTPException(status_code=503, detail="JWT secret is not configured")
        try:
            claims = jwt.decode(
                token, key, algorithms=["HS256"], options={"require": ["sub", "jti", "iat", "exp"]}
            )
            if not isinstance(claims["sub"], str) or not isinstance(claims["jti"], str):
                raise jwt.InvalidTokenError("invalid claims")
        except jwt.PyJWTError:
            raise unauthorized("invalid or expired token") from None
        token_hash = sha256(claims["jti"].encode()).hexdigest()
        account = self.find_session(token_hash, claims["sub"])
        if account is None:
            raise unauthorized("invalid or expired token")
        return account, token_hash


def authenticate(
    request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer)]
) -> None:
    if is_public(request.scope.get("endpoint")):
        return
    if credentials is None:
        raise unauthorized("bearer token required")
    guard: SessionGuard = request.app.state.services.guard
    request.state.account, request.state.token_hash = guard.verify(credentials.credentials)

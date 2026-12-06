"""JWT authentication guard; endpoints are private unless marked public."""

from typing import Callable, TypeVar
import hashlib

import jwt
from fastapi import HTTPException, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text

from eke_ops.core.config import settings
from eke_ops.infrastructure.db.session import engine
from eke_ops.modules.identity.dto import AuthenticatedAccount

F = TypeVar("F", bound=Callable)
bearer = HTTPBearer(auto_error=False)


def public(endpoint: F) -> F:
    """Mark an endpoint as public; put this below the FastAPI route decorator."""
    endpoint.__public__ = True
    return endpoint


def signing_key() -> str:
    if len(settings.jwt_secret_key.encode()) < 32:
        raise HTTPException(status_code=503, detail="JWT secret is not configured")
    return settings.jwt_secret_key


def authenticate(request: Request, credentials: HTTPAuthorizationCredentials | None = Security(bearer)) -> None:
    endpoint = request.scope.get("endpoint")
    if getattr(endpoint, "__public__", False):
        return
    if credentials is None:
        raise HTTPException(status_code=401, detail="bearer token required", headers={"WWW-Authenticate": "Bearer"})
    try:
        claims = jwt.decode(credentials.credentials, signing_key(), algorithms=["HS256"],
                            options={"require": ["sub", "jti", "iat", "exp"]})
        if not isinstance(claims["sub"], str) or not isinstance(claims["jti"], str):
            raise jwt.InvalidTokenError("invalid claims")
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="invalid or expired token", headers={"WWW-Authenticate": "Bearer"}) from exc
    token_hash = hashlib.sha256(claims["jti"].encode()).hexdigest()
    with engine.connect() as connection:
        account = connection.execute(text("""SELECT a.id, a.email, a.display_name, a.user_id
            FROM eke_dev.account_sessions s JOIN eke_dev.accounts a ON a.id = s.account_id
            WHERE s.token_hash = :token_hash AND s.account_id = :account_id AND s.expires_at > now()"""),
            {"token_hash": token_hash, "account_id": claims["sub"]}).mappings().first()
    if account is None:
        raise HTTPException(status_code=401, detail="invalid or expired token", headers={"WWW-Authenticate": "Bearer"})
    request.state.account = AuthenticatedAccount.from_row(account)
    request.state.token_hash = token_hash

"""JWT authentication guard; endpoints are private unless marked public."""

from typing import Callable, TypeVar
import hashlib

import jwt
from fastapi import HTTPException, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from eke_ops.core.config import settings
from eke_ops.infrastructure.database.session import engine
from eke_ops.infrastructure.database.models import Account, AccountSession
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
    with Session(engine) as session:
        account = session.scalar(select(Account).join(
            AccountSession, AccountSession.account_id == Account.id
        ).where(AccountSession.token_hash == token_hash, AccountSession.account_id == claims["sub"],
                AccountSession.expires_at > func.now()))
        if account is None:
            raise HTTPException(status_code=401, detail="invalid or expired token", headers={"WWW-Authenticate": "Bearer"})
        request.state.account = AuthenticatedAccount(
            id=account.id, email=account.email, display_name=account.display_name, user_id=account.user_id,
        )
    request.state.token_hash = token_hash

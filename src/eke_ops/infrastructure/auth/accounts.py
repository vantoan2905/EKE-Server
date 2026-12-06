"""Local demo accounts. These sessions do not grant document access."""

import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from eke_ops.api.dto import (AccountResponse, Credentials, ForgotPassword, LoginResponse,
                             MessageResponse, Registration, ResetPassword)
from eke_ops.core.config import settings
from eke_ops.infrastructure.db.session import engine
from eke_ops.infrastructure.auth.guard import public, signing_key

router = APIRouter(prefix="/auth", tags=["Demo authentication"])
ITERATIONS = 600_000
logger = logging.getLogger("uvicorn.error")


def password_hash(password: str, salt: str) -> str:
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS)
    return f"{salt}${digest.hex()}"


def normalize_email(email: str) -> str:
    value = email.strip().lower()
    if value.count("@") != 1 or any(not part for part in value.split("@")) or any(c.isspace() for c in value):
        raise HTTPException(status_code=422, detail="invalid email")
    return value


def demo_enabled() -> None:
    if not settings.enable_demo_auth:
        raise HTTPException(status_code=503, detail="demo authentication is disabled")


def reset_enabled() -> None:
    demo_enabled()
    if not settings.enable_demo_password_reset:
        raise HTTPException(status_code=503, detail="demo password reset is disabled")
    if not settings.demo_reset_url:
        raise HTTPException(status_code=503, detail="demo reset URL is not configured")


@router.post("/forgot-password", status_code=202, dependencies=[Depends(reset_enabled)], response_model=MessageResponse)
@public
def forgot_password(body: ForgotPassword) -> MessageResponse:
    email = normalize_email(body.email)
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    with engine.begin() as connection:
        account_id = connection.execute(text("SELECT id FROM eke_dev.accounts WHERE email = :email"),
                                        {"email": email}).scalar_one_or_none()
        if account_id:
            connection.execute(text("""INSERT INTO eke_dev.password_reset_tokens (token_hash, account_id, expires_at)
                VALUES (:token_hash, :account_id, now() + interval '15 minutes')
                ON CONFLICT (account_id) DO UPDATE SET token_hash = EXCLUDED.token_hash, expires_at = EXCLUDED.expires_at"""),
                {"token_hash": token_hash, "account_id": account_id})
    if account_id:
        logger.warning("Local demo password reset link: %s#reset-password=%s", settings.demo_reset_url.split("#", 1)[0], token)
    return MessageResponse(detail="If the account exists, a reset link has been issued.")


@router.post("/reset-password", dependencies=[Depends(reset_enabled)], response_model=MessageResponse)
@public
def reset_password(body: ResetPassword) -> MessageResponse:
    token_hash = hashlib.sha256(body.token.encode()).hexdigest()
    encoded = password_hash(body.password, secrets.token_hex(16))
    with engine.begin() as connection:
        account_id = connection.execute(text("""DELETE FROM eke_dev.password_reset_tokens
            WHERE token_hash = :token_hash AND expires_at > now() RETURNING account_id"""),
            {"token_hash": token_hash}).scalar_one_or_none()
        if account_id is None:
            raise HTTPException(status_code=400, detail="invalid or expired reset link")
        connection.execute(text("UPDATE eke_dev.accounts SET password_hash = :password WHERE id = :id"),
                           {"password": encoded, "id": account_id})
        connection.execute(text("DELETE FROM eke_dev.account_sessions WHERE account_id = :id"), {"id": account_id})
    return MessageResponse(detail="password updated")


@router.post("/register", status_code=201, dependencies=[Depends(demo_enabled)], response_model=AccountResponse)
@public
def register(body: Registration) -> AccountResponse:
    name = body.display_name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="display name required")
    account = {"id": str(uuid4()), "email": normalize_email(body.email), "display_name": name,
               "password_hash": password_hash(body.password, secrets.token_hex(16))}
    try:
        with engine.begin() as connection:
            connection.execute(text("""INSERT INTO eke_dev.accounts
                (id, email, display_name, password_hash)
                VALUES (:id, :email, :display_name, :password_hash)"""), account)
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="email already registered") from exc
    return AccountResponse(id=account["id"], email=account["email"], display_name=account["display_name"])


@router.post("/login", dependencies=[Depends(demo_enabled)], response_model=LoginResponse)
@public
def login(body: Credentials) -> LoginResponse:
    key = signing_key()
    email = normalize_email(body.email)
    with engine.begin() as connection:
        account = connection.execute(text("SELECT * FROM eke_dev.accounts WHERE email = :email"),
                                     {"email": email}).mappings().first()
        stored = account["password_hash"] if account else password_hash("invalid-password", "00" * 16)
        salt = stored.split("$", 1)[0]
        if not hmac.compare_digest(password_hash(body.password, salt), stored) or account is None:
            raise HTTPException(status_code=401, detail="invalid email or password")
        jti = secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(hours=8)
        token = jwt.encode({"sub": account["id"], "jti": jti, "iat": now, "exp": expires_at}, key, algorithm="HS256")
        connection.execute(text("""INSERT INTO eke_dev.account_sessions (token_hash, account_id, expires_at)
            VALUES (:token_hash, :account_id, :expires_at)"""),
            {"token_hash": hashlib.sha256(jti.encode()).hexdigest(), "account_id": account["id"], "expires_at": expires_at})
    return LoginResponse(access_token=token, token_type="bearer", expires_in=28800,
                         user=AccountResponse(id=account["id"], email=account["email"],
                                              display_name=account["display_name"]))


@router.get("/me", dependencies=[Depends(demo_enabled)], response_model=AccountResponse)
def me(request: Request) -> AccountResponse:
    return AccountResponse(id=request.state.account.id, email=request.state.account.email,
                           display_name=request.state.account.display_name)


@router.post("/logout", status_code=204, dependencies=[Depends(demo_enabled)])
def logout(request: Request) -> None:
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM eke_dev.account_sessions WHERE token_hash = :token_hash"),
                           {"token_hash": request.state.token_hash})

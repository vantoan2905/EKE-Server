import hashlib
import hmac
import secrets
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt

from eke_ops.modules.authentication.dto import (
    AccountResponse,
    Credentials,
    ForgotPassword,
    LoginResponse,
    MessageResponse,
    Registration,
    ResetPassword,
)
from eke_ops.modules.authentication.ports import (
    AccountStore,
    DuplicateAccountError,
    NewAccount,
)

from .authentication_error import AuthenticationError
from .credentials import normalize_email, password_hash


class AuthenticationService:
    def __init__(
        self,
        accounts: AccountStore,
        demo_enabled_flag: bool,
        reset_enabled_flag: bool,
        demo_reset_url: str,
        jwt_secret_key: str,
        deliver_reset: Callable[[str, str], None] | None = None,
    ) -> None:
        self.accounts = accounts
        self.demo_enabled_flag = demo_enabled_flag
        self.reset_enabled_flag = reset_enabled_flag
        self.demo_reset_url = demo_reset_url
        self.jwt_secret_key = jwt_secret_key
        self.deliver_reset = deliver_reset

    def demo_enabled(self) -> None:
        if not self.demo_enabled_flag:
            raise AuthenticationError("demo_disabled")

    def reset_enabled(self) -> None:
        self.demo_enabled()
        if not self.reset_enabled_flag or self.deliver_reset is None:
            raise AuthenticationError("reset_disabled")
        if not self.demo_reset_url:
            raise AuthenticationError("reset_url_missing")

    def forgot_password(self, body: ForgotPassword) -> MessageResponse:
        email = normalize_email(body.email)
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        if self.deliver_reset is not None and self.accounts.issue_reset(email, token_hash):
            base_url = self.demo_reset_url.split("#", 1)[0]
            self.deliver_reset(email, f"{base_url}#reset-password={token}")
        return MessageResponse(detail="If the account exists, a reset link has been issued.")

    def reset_password(self, body: ResetPassword) -> MessageResponse:
        token_hash = hashlib.sha256(body.token.encode()).hexdigest()
        encoded = password_hash(body.password, secrets.token_hex(16))
        if not self.accounts.consume_reset(token_hash, encoded):
            raise AuthenticationError("invalid_reset")
        return MessageResponse(detail="password updated")

    def register(self, body: Registration) -> AccountResponse:
        name = body.display_name.strip()
        if not name:
            raise AuthenticationError("display_name_required")
        account = NewAccount(
            id=str(uuid4()),
            email=normalize_email(body.email),
            display_name=name,
            password_hash=password_hash(body.password, secrets.token_hex(16)),
        )
        try:
            self.accounts.create_account(account)
        except DuplicateAccountError as exc:
            raise AuthenticationError("email_taken") from exc
        return AccountResponse(
            id=account.id, email=account.email, display_name=account.display_name
        )

    def login(self, body: Credentials) -> LoginResponse:
        key = self.jwt_secret_key
        if len(key.encode()) < 32:
            raise AuthenticationError("jwt_secret_missing")
        email = normalize_email(body.email)
        account = self.accounts.get_account(email)
        stored = (
            account.password_hash
            if account
            else secrets.token_hex(16) + "$" + secrets.token_hex(32)
        )
        salt = stored.split("$", 1)[0]
        if not hmac.compare_digest(password_hash(body.password, salt), stored) or account is None:
            raise AuthenticationError("invalid_credentials")
        jti = secrets.token_urlsafe(32)
        now = datetime.now(UTC)
        expires_at = now + timedelta(hours=8)
        token = jwt.encode(
            {"sub": account.id, "jti": jti, "iat": now, "exp": expires_at}, key, algorithm="HS256"
        )
        self.accounts.create_session(
            hashlib.sha256(jti.encode()).hexdigest(), account.id, expires_at
        )
        user = AccountResponse(
            id=account.id, email=account.email, display_name=account.display_name
        )
        return LoginResponse(
            access_token=token,
            token_type="bearer",
            expires_in=int((expires_at - now).total_seconds()),
            user=user,
        )

    def logout(self, token_hash: str) -> None:
        self.accounts.remove_session(token_hash)

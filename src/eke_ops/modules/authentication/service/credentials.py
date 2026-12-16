import hashlib

from .authentication_error import AuthenticationError

ITERATIONS = 600_000


def password_hash(password: str, salt: str) -> str:
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS)
    return f"{salt}${digest.hex()}"


def normalize_email(email: str) -> str:
    value = email.strip().lower()
    if (
        value.count("@") != 1
        or any(not part for part in value.split("@"))
        or any(c.isspace() for c in value)
    ):
        raise AuthenticationError("invalid_email")
    return value

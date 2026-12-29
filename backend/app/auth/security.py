"""Password hashing (Argon2id preferred, scrypt fallback for dev) and JWT helpers."""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from jose import JWTError, jwt

from app.config import get_settings

logger = logging.getLogger(__name__)

JWT_ALGORITHM = "HS256"

try:
    from argon2 import PasswordHasher
    from argon2.exceptions import InvalidHashError, VerifyMismatchError

    _argon2_hasher: PasswordHasher | None = PasswordHasher()
    HASH_BACKEND = "argon2id"
except ImportError:
    _argon2_hasher = None
    InvalidHashError = Exception  # type: ignore[assignment,misc]
    VerifyMismatchError = Exception  # type: ignore[assignment,misc]
    HASH_BACKEND = "scrypt"
    logger.warning(
        "argon2-cffi is not installed; using stdlib scrypt fallback for local dev. "
        "Install argon2-cffi for production Argon2id password hashing."
    )


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id (or scrypt if unavailable in dev)."""
    if _argon2_hasher is not None:
        return _argon2_hasher.hash(password)

    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
    return "scrypt$" + base64.b64encode(salt).decode("ascii") + "$" + base64.b64encode(derived).decode("ascii")


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against its stored Argon2id or scrypt hash."""
    if stored_hash.startswith("$argon2"):
        if _argon2_hasher is None:
            return False
        try:
            return _argon2_hasher.verify(stored_hash, password)
        except (VerifyMismatchError, InvalidHashError):
            return False

    if stored_hash.startswith("scrypt$"):
        parts = stored_hash.split("$")
        if len(parts) != 3:
            return False
        try:
            salt = base64.b64decode(parts[1])
            expected = base64.b64decode(parts[2])
        except Exception:
            return False
        derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=len(expected))
        return hmac.compare_digest(derived, expected)

    return False


def create_access_token(user_id: int, email: str) -> tuple[str, int]:
    """Create a short-lived signed JWT access token and return (token, expires_in_seconds)."""
    settings = get_settings()
    expires_delta = timedelta(minutes=settings.john_access_token_minutes)
    now = datetime.now(timezone.utc)
    expire = now + expires_delta
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "email": email,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    token = jwt.encode(payload, settings.john_secret_key, algorithm=JWT_ALGORITHM)
    return token, int(expires_delta.total_seconds())


def decode_access_token(token: str) -> dict[str, Any] | None:
    """Decode and validate an access JWT, returning None if invalid or expired."""
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.john_secret_key, algorithms=[JWT_ALGORITHM])
    except JWTError:
        return None
    if payload.get("type") != "access" or not payload.get("sub"):
        return None
    return payload


def generate_refresh_token() -> str:
    """Generate a high-entropy opaque refresh token."""
    return secrets.token_urlsafe(48)


def hash_refresh_token(raw_token: str) -> str:
    """Hash an opaque refresh token for storage (never store raw tokens)."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

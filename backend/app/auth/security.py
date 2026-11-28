"""Password hashing and JWT token helpers."""

import uuid
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

from app.config import get_settings
from app.errors import AppError


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    return bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def create_access_token(user_id: uuid.UUID, role: str) -> tuple[str, int]:
    """Issue a signed HS256 JWT expiring after settings.jwt_expire_minutes."""
    settings = get_settings()
    now = datetime.now(UTC)
    expires_in = settings.jwt_expire_seconds
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_in)).timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, expires_in


def decode_access_token(token: str) -> dict:
    """Decode and validate an incoming JWT bearer token."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.ExpiredSignatureError as exc:
        raise AppError(401, "UNAUTHORIZED", "Your session has expired – please sign in again.") from exc
    except jwt.InvalidTokenError as exc:
        raise AppError(401, "UNAUTHORIZED", "Invalid authentication token.") from exc

    if not payload.get("sub"):
        raise AppError(401, "UNAUTHORIZED", "Invalid authentication token.")
    return payload

"""Password hashing and JWT token helpers."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

from app.auth.config import get_auth_settings
from app.core.exceptions import AppError

# CC-14 D4: checked when no user matches the email, so a missing account takes as long as a
# wrong password and response time does not reveal which emails exist. Hash of a random
# value that is not stored anywhere; no password can be known to match it.
DUMMY_PASSWORD_HASH = "$2b$12$RG2QxJDxeH0ibj8Y3Rf85.d6GmXUX0oiTwA7lIy6GMpQENL3Ts58K"  # noqa: S105


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


async def verify_password_async(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password off the asyncio event loop."""
    return await asyncio.to_thread(verify_password, plain_password, password_hash)


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    return bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


async def hash_password_async(plain_password: str) -> str:
    """Hash a plaintext password off the asyncio event loop."""
    return await asyncio.to_thread(hash_password, plain_password)


def create_access_token(user_id: uuid.UUID, role: str) -> tuple[str, int]:
    """Issue a signed HS256 JWT expiring after settings.jwt_expire_minutes."""
    settings = get_auth_settings()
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
    settings = get_auth_settings()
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

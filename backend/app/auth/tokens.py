from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt

from backend.app.config import require_jwt_secret_key, settings

ALGORITHM = "HS256"


def create_access_token(user_id: UUID) -> str:
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=settings.jwt_access_token_expire_minutes)
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": expires_at,
    }
    return jwt.encode(payload, require_jwt_secret_key(), algorithm=ALGORITHM)


def decode_access_token(token: str) -> UUID:
    payload = jwt.decode(
        token,
        require_jwt_secret_key(),
        algorithms=[ALGORITHM],
        options={"require": ["exp", "sub"]},
    )
    return UUID(payload["sub"])

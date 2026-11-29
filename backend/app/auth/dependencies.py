from collections.abc import Awaitable, Callable
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.auth.tokens import decode_access_token
from backend.app.database import get_db_session
from backend.app.errors import ApiError
from backend.app.models.user import User
from backend.app.schemas.auth import UserRole

bearer_scheme = HTTPBearer(auto_error=False)


def _unauthorized() -> ApiError:
    return ApiError(401, "UNAUTHORIZED", "Token is missing, invalid, or expired.")


async def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> User:
    if credentials is None:
        raise _unauthorized()

    try:
        user_id: UUID = decode_access_token(credentials.credentials)
    except (jwt.InvalidTokenError, ValueError):
        raise _unauthorized() from None

    user = await session.scalar(select(User).where(User.id == user_id))
    if user is None or not user.active:
        raise _unauthorized()
    return user


def require_role(*allowed_roles: UserRole) -> Callable[..., Awaitable[User]]:
    allowed = frozenset(role.value for role in allowed_roles)

    async def role_guard(
        user: Annotated[User, Depends(get_current_user)],
    ) -> User:
        if user.role not in allowed:
            raise ApiError(403, "FORBIDDEN", "Your role cannot perform this action.")
        return user

    return role_guard

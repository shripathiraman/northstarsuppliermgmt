"""FastAPI authentication and role-based authorization dependencies."""

import uuid
from collections.abc import Callable

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import decode_access_token
from app.db.session import get_db
from app.errors import AppError
from app.models.enums import UserRole
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Resolve and validate the signed-in user from the Bearer JWT."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise AppError(401, "UNAUTHORIZED", "Authentication credentials were not provided.")

    payload = decode_access_token(credentials.credentials)
    try:
        user_id = uuid.UUID(str(payload["sub"]))
    except ValueError as exc:
        raise AppError(401, "UNAUTHORIZED", "Invalid authentication token.") from exc

    user = db.scalar(select(User).where(User.id == user_id, User.active.is_(True)))
    if user is None:
        raise AppError(401, "UNAUTHORIZED", "User account is unavailable or inactive.")
    return user


def require_role(*allowed_roles: UserRole) -> Callable[[User], User]:
    """Enforce role-based write access."""

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise AppError(403, "FORBIDDEN", "Your role is not permitted to perform this action.")
        return current_user

    return _checker

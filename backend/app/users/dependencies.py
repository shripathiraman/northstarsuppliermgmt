"""User domain dependencies."""

import uuid

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_role
from app.core.database import get_db
from app.core.enums import UserRole
from app.core.exceptions import AppError
from app.users.models import User

ADMIN_ONLY = require_role(UserRole.ADMIN)


async def valid_user_id(
    user_id: uuid.UUID,
    _: User = Depends(ADMIN_ONLY),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Resolve a user by ID or raise 404 USER_NOT_FOUND."""
    user = await db.get(User, user_id)
    if user is None:
        raise AppError(404, "USER_NOT_FOUND", "User not found.")
    return user

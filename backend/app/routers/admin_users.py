"""ADMIN-only user management routes."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.auth.dependencies import require_role
from app.db.session import get_db
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.auth import UserCreate, UserDetailOut, UserUpdate
from app.schemas.common import PaginatedResponse
from app.services import user_service

router = APIRouter(prefix="/admin/users", tags=["Admin Users"])
ADMIN_ONLY = require_role(UserRole.ADMIN)


@router.get("", response_model=PaginatedResponse[UserDetailOut])
def list_admin_users(
    q: str | None = Query(default=None),
    role: UserRole | None = Query(default=None),
    active: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=25, ge=1, le=100),
    _: User = Depends(ADMIN_ONLY),
    db: Session = Depends(get_db),
) -> PaginatedResponse[UserDetailOut]:
    """List or search internal user accounts (ADMIN only)."""
    items, total = user_service.list_users(
        db, q=q, role=role, active=active, page=page, size=size
    )
    return PaginatedResponse[UserDetailOut](
        items=[UserDetailOut.model_validate(u) for u in items],
        page=page,
        size=size,
        total=total,
    )


@router.post("", response_model=UserDetailOut, status_code=status.HTTP_201_CREATED)
def create_admin_user(
    payload: UserCreate,
    current_user: User = Depends(ADMIN_ONLY),
    db: Session = Depends(get_db),
) -> UserDetailOut:
    """Create a new internal user account (ADMIN only)."""
    user = user_service.create_user(db, payload, current_user)
    return UserDetailOut.model_validate(user)


@router.get("/{user_id}", response_model=UserDetailOut)
def get_admin_user(
    user_id: uuid.UUID,
    _: User = Depends(ADMIN_ONLY),
    db: Session = Depends(get_db),
) -> UserDetailOut:
    """Fetch a single internal user account by ID (ADMIN only)."""
    return UserDetailOut.model_validate(user_service.get_user(db, user_id))


@router.patch("/{user_id}", response_model=UserDetailOut)
def update_admin_user(
    user_id: uuid.UUID,
    payload: UserUpdate,
    current_user: User = Depends(ADMIN_ONLY),
    db: Session = Depends(get_db),
) -> UserDetailOut:
    """Update an internal user account, role, status, or password (ADMIN only)."""
    user = user_service.update_user(db, user_id, payload, current_user)
    return UserDetailOut.model_validate(user)

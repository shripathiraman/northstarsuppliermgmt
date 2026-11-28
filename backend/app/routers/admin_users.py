"""ADMIN-only user management routes."""

import uuid

from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlalchemy.orm import Session

from app.auth.dependencies import require_role
from app.db.session import get_db
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.auth import UserCreate, UserDetailOut, UserUpdate
from app.schemas.common import PaginatedResponse
from app.services import user_service
from app.services.concurrency_service import (
    compute_request_hash,
    format_etag,
    parse_if_match,
    run_idempotent,
)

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
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(ADMIN_ONLY),
    db: Session = Depends(get_db),
):
    """Create a new internal user account (ADMIN only)."""

    def _exec():
        user = user_service.create_user(db, payload, current_user, commit=False)
        out = UserDetailOut.model_validate(user)
        return out, {"ETag": format_etag(out.version)}

    return run_idempotent(
        db,
        actor=current_user,
        method="POST",
        path="/api/v1/admin/users",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(payload.model_dump(mode="json")),
        status_code=status.HTTP_201_CREATED,
        execute=_exec,
    )


@router.get("/{user_id}", response_model=UserDetailOut)
def get_admin_user(
    user_id: uuid.UUID,
    response: Response,
    _: User = Depends(ADMIN_ONLY),
    db: Session = Depends(get_db),
) -> UserDetailOut:
    """Fetch a single internal user account by ID (ADMIN only)."""
    out = UserDetailOut.model_validate(user_service.get_user(db, user_id))
    response.headers["ETag"] = format_etag(out.version)
    return out


@router.patch("/{user_id}", response_model=UserDetailOut)
def update_admin_user(
    user_id: uuid.UUID,
    payload: UserUpdate,
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(ADMIN_ONLY),
    db: Session = Depends(get_db),
):
    """Update an internal user account, role, status, or password (ADMIN only)."""
    expected_version = parse_if_match(if_match)

    def _exec():
        user = user_service.update_user(
            db,
            user_id,
            payload,
            current_user,
            expected_version=expected_version,
            commit=False,
        )
        out = UserDetailOut.model_validate(user)
        return out, {"ETag": format_etag(out.version)}

    return run_idempotent(
        db,
        actor=current_user,
        method="PATCH",
        path=f"/api/v1/admin/users/{user_id}",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(
            {
                "if_match": expected_version,
                "body": payload.model_dump(mode="json", exclude_unset=True),
            }
        ),
        status_code=status.HTTP_200_OK,
        execute=_exec,
    )

"""Authentication and user lookup routes."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.auth.schemas import LoginRequest, LoginResponse, UserSummary
from app.auth.security import create_access_token, verify_password_async
from app.core.audit import record_audit_event
from app.core.database import get_db
from app.core.enums import AuditAction, UserRole
from app.core.exceptions import AppError
from app.users.models import User

router = APIRouter(tags=["Auth"])


@router.post("/auth/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest, db: AsyncSession = Depends(get_db)
) -> LoginResponse:
    """Authenticate an internal user and issue an HS256 JWT."""
    user = await db.scalar(
        select(User).where(func.lower(User.email) == str(payload.email).lower(), User.active.is_(True))
    )
    if user is None or not await verify_password_async(payload.password, user.password_hash):
        raise AppError(401, "UNAUTHORIZED", "Email or password is incorrect.")

    token, expires_in = create_access_token(user.id, user.role.value)
    record_audit_event(
        db,
        entity_type="USER",
        entity_id=user.id,
        contract_id=None,
        action=AuditAction.LOGIN,
        actor_user_id=user.id,
        details={"email": user.email},
    )
    await db.commit()

    return LoginResponse(
        access_token=token,
        token_type="bearer",
        expires_in=expires_in,
        user=UserSummary.model_validate(user),
    )


@router.get("/auth/me", response_model=UserSummary)
async def get_me(current_user: User = Depends(get_current_user)) -> UserSummary:
    """Return the currently authenticated user."""
    return UserSummary.model_validate(current_user)


@router.get("/users", response_model=list[UserSummary])
async def list_users(
    role: UserRole | None = Query(default=None),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[UserSummary]:
    """List active users (optionally filtered by role) for owner/approver selection."""
    stmt = select(User).where(User.active.is_(True))
    if role is not None:
        stmt = stmt.where(User.role == role)
    users = (await db.scalars(stmt.order_by(User.full_name.asc()))).all()
    return [UserSummary.model_validate(u) for u in users]

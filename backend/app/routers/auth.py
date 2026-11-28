"""Authentication and user lookup routes."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.security import create_access_token, verify_password
from app.db.session import get_db
from app.errors import AppError
from app.models.enums import AuditAction, UserRole
from app.models.user import User
from app.schemas.auth import LoginRequest, LoginResponse, UserSummary
from app.services.audit_service import record_audit_event

router = APIRouter(tags=["Auth"])


@router.post("/auth/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> LoginResponse:
    """Authenticate an internal user and issue an HS256 JWT."""
    user = db.scalar(
        select(User).where(func.lower(User.email) == str(payload.email).lower(), User.active.is_(True))
    )
    if user is None or not verify_password(payload.password, user.password_hash):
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
    db.commit()

    return LoginResponse(
        access_token=token,
        token_type="bearer",
        expires_in=expires_in,
        user=UserSummary.model_validate(user),
    )


@router.get("/auth/me", response_model=UserSummary)
def get_me(current_user: User = Depends(get_current_user)) -> UserSummary:
    """Return the currently authenticated user."""
    return UserSummary.model_validate(current_user)


@router.get("/users", response_model=list[UserSummary])
def list_users(
    role: UserRole | None = Query(default=None),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[UserSummary]:
    """List active users (optionally filtered by role) for owner/approver selection."""
    stmt = select(User).where(User.active.is_(True))
    if role is not None:
        stmt = stmt.where(User.role == role)
    users = db.scalars(stmt.order_by(User.full_name.asc())).all()
    return [UserSummary.model_validate(u) for u in users]

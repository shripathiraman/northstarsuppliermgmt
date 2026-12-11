"""Authentication and user lookup routes."""

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.auth.login_guard import enforce_login_rate_limit, log_failed_login
from app.auth.schemas import LoginRequest, LoginResponse, UserLookupOut, UserSummary
from app.auth.security import DUMMY_PASSWORD_HASH, create_access_token, verify_password_async
from app.core.audit import record_audit_event
from app.core.database import get_db
from app.core.enums import AuditAction, UserRole
from app.core.exceptions import AppError
from app.core.rate_limit import (
    RateLimiter,
    RateLimitSettings,
    get_rate_limit_settings,
    get_rate_limiter,
)
from app.users.models import User

router = APIRouter(tags=["Auth"])


@router.post(
    "/auth/login",
    response_model=LoginResponse,
    responses={
        401: {"description": "UNAUTHORIZED: email or password is incorrect"},
        429: {"description": "RATE_LIMITED: too many attempts for this email or client"},
    },
)
async def login(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    limiter: RateLimiter = Depends(get_rate_limiter),
    limits: RateLimitSettings = Depends(get_rate_limit_settings),
) -> LoginResponse:
    """Authenticate an internal user and issue an HS256 JWT (rate limited per email and per IP)."""
    email = str(payload.email).lower()
    client_ip = request.client.host if request.client else "unknown"
    enforce_login_rate_limit(limiter, limits, email=email, client_ip=client_ip)

    user = await db.scalar(
        select(User).where(func.lower(User.email) == email, User.active.is_(True))
    )
    # D4: always run one bcrypt check so timing does not reveal whether the email exists.
    password_ok = await verify_password_async(
        payload.password, user.password_hash if user is not None else DUMMY_PASSWORD_HASH
    )
    if user is None or not password_ok:
        log_failed_login(email=email, client_ip=client_ip, user_found=user is not None)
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


@router.get("/users/lookup", response_model=list[UserLookupOut])
async def lookup_users(
    role: UserRole | None = Query(default=None),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[UserLookupOut]:
    """List active users (optionally by role) for owner, step and delegate pickers, without email."""
    stmt = select(User).where(User.active.is_(True))
    if role is not None:
        stmt = stmt.where(User.role == role)
    users = (await db.scalars(stmt.order_by(User.full_name.asc()))).all()
    return [UserLookupOut.model_validate(u) for u in users]

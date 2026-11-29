from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from backend.app.auth.dependencies import get_current_user
from backend.app.auth.passwords import verify_dummy_password, verify_password
from backend.app.auth.tokens import create_access_token
from backend.app.config import settings
from backend.app.database import get_db_session
from backend.app.errors import ApiError
from backend.app.models.user import User
from backend.app.schemas.auth import (
    LoginRequest,
    LoginResponse,
    UserRole,
    UserSummaryResponse,
)

public_router = APIRouter(prefix="/auth", tags=["Auth"])
protected_router = APIRouter(prefix="/auth", tags=["Auth"])
users_router = APIRouter(tags=["Auth"])


@public_router.post("/login", response_model=LoginResponse)
async def login(
    request: LoginRequest,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> LoginResponse:
    email = str(request.email).strip().lower()
    user = await session.scalar(select(User).where(func.lower(User.email) == email))
    if user is None or not user.active:
        await run_in_threadpool(verify_dummy_password, request.password)
        raise ApiError(401, "UNAUTHORIZED", "Email or password is incorrect.")
    if not await run_in_threadpool(
        verify_password,
        request.password,
        user.password_hash,
    ):
        raise ApiError(401, "UNAUTHORIZED", "Email or password is incorrect.")

    return LoginResponse(
        access_token=create_access_token(user.id),
        expires_in=settings.jwt_access_token_expire_minutes * 60,
        user=UserSummaryResponse.model_validate(user),
    )


@protected_router.get("/me", response_model=UserSummaryResponse)
async def current_user(
    user: Annotated[User, Depends(get_current_user)],
) -> UserSummaryResponse:
    return UserSummaryResponse.model_validate(user)


@users_router.get("/users", response_model=list[UserSummaryResponse])
async def list_users(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    role: UserRole | None = None,
) -> list[UserSummaryResponse]:
    statement = select(User).where(User.active.is_(True)).order_by(User.full_name)
    if role is not None:
        statement = statement.where(User.role == role.value)
    users = await session.scalars(statement)
    return [UserSummaryResponse.model_validate(user) for user in users]

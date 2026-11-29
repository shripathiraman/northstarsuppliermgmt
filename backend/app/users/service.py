"""Admin user management business logic."""

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.schemas import UserCreate, UserUpdate
from app.auth.security import hash_password_async
from app.core.audit import record_audit_event
from app.core.concurrency import check_expected_version
from app.core.database import escape_like
from app.core.enums import AuditAction, UserRole
from app.core.exceptions import AppError
from app.users.models import User


def _normalize_email(email: str) -> str:
    return email.strip().lower()


async def _check_email_unique(
    db: AsyncSession,
    *,
    email: str,
    exclude_id: uuid.UUID | None = None,
) -> None:
    stmt = select(User.id).where(func.lower(User.email) == email.lower())
    if exclude_id is not None:
        stmt = stmt.where(User.id != exclude_id)
    if await db.scalar(stmt) is not None:
        raise AppError(
            409,
            "USER_EMAIL_DUPLICATE",
            "A user with this email already exists.",
        )


async def list_users(
    db: AsyncSession,
    *,
    q: str | None = None,
    role: UserRole | None = None,
    active: bool | None = None,
    page: int = 1,
    size: int = 25,
) -> tuple[list[User], int]:
    """List internal users with optional search, role, and active filters."""
    filters = []
    if q and q.strip():
        pattern = f"%{escape_like(q.strip())}%"
        filters.append(
            or_(
                User.full_name.ilike(pattern, escape="\\"),
                User.email.ilike(pattern, escape="\\"),
                User.department.ilike(pattern, escape="\\"),
            )
        )
    if role is not None:
        filters.append(User.role == role)
    if active is not None:
        filters.append(User.active.is_(active))

    total = await db.scalar(select(func.count(User.id)).where(*filters)) or 0
    items = list(
        (
            await db.scalars(
                select(User)
                .where(*filters)
                .order_by(User.active.desc(), User.full_name.asc(), User.email.asc())
                .offset((page - 1) * size)
                .limit(size)
            )
        ).all()
    )
    return items, int(total)


async def get_user(db: AsyncSession, user_id: uuid.UUID) -> User:
    """Return a user by ID or raise 404 USER_NOT_FOUND."""
    user = await db.get(User, user_id)
    if user is None:
        raise AppError(404, "USER_NOT_FOUND", "User not found.")
    return user


async def create_user(
    db: AsyncSession,
    payload: UserCreate,
    actor: User,
    *,
    commit: bool = True,
) -> User:
    """Create a new internal user and record USER_CREATED."""
    email = _normalize_email(str(payload.email))
    await _check_email_unique(db, email=email)

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        role=payload.role,
        department=payload.department,
        password_hash=await hash_password_async(payload.password),
        active=payload.active,
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "USER_EMAIL_DUPLICATE",
            "A user with this email already exists.",
        ) from exc

    record_audit_event(
        db,
        entity_type="USER",
        entity_id=user.id,
        action=AuditAction.USER_CREATED,
        actor_user_id=actor.id,
        details={
            "email": user.email,
            "role": user.role.value,
            "active": user.active,
        },
    )
    await db.flush()
    if commit:
        try:
            await db.commit()
        except IntegrityError as exc:
            await db.rollback()
            raise AppError(
                409,
                "USER_EMAIL_DUPLICATE",
                "A user with this email already exists.",
            ) from exc
        await db.refresh(user)
    return user


def _enforce_self_guardrails(user: User, actor: User, updates: dict[str, object]) -> None:
    if user.id != actor.id:
        return
    if updates.get("active") is False:
        raise AppError(
            409,
            "SELF_DEACTIVATION_FORBIDDEN",
            "You cannot deactivate your own account.",
        )
    if "role" in updates and updates["role"] != UserRole.ADMIN:
        raise AppError(
            409,
            "SELF_ROLE_CHANGE_FORBIDDEN",
            "You cannot remove your own ADMIN role.",
        )


async def _apply_user_updates(user: User, updates: dict[str, object]) -> list[str]:
    changed_fields: list[str] = []
    if "password" in updates:
        user.password_hash = await hash_password_async(str(updates.pop("password")))
        changed_fields.append("password")

    for field, val in updates.items():
        if getattr(user, field) != val:
            setattr(user, field, val)
            changed_fields.append(field)
    return changed_fields


async def update_user(
    db: AsyncSession,
    user_id: uuid.UUID,
    payload: UserUpdate,
    actor: User,
    *,
    expected_version: int | None = None,
    commit: bool = True,
) -> User:
    """Partially update a user's profile, role, active state, or password."""
    user = await db.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None:
        raise AppError(404, "USER_NOT_FOUND", "User not found.")

    check_expected_version(
        user.version,
        expected_version,
        entity_label="User",
        error_code="STALE_USER_VERSION",
    )

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return user

    _enforce_self_guardrails(user, actor, updates)

    if "email" in updates:
        updates["email"] = _normalize_email(str(updates["email"]))
        await _check_email_unique(db, email=updates["email"], exclude_id=user.id)

    changed_fields = await _apply_user_updates(user, updates)

    if changed_fields:
        user.version += 1
        record_audit_event(
            db,
            entity_type="USER",
            entity_id=user.id,
            action=AuditAction.USER_UPDATED,
            actor_user_id=actor.id,
            details={
                "email": user.email,
                "changed_fields": changed_fields,
                "role": user.role.value,
                "active": user.active,
            },
        )
    try:
        await db.flush()
        if commit:
            await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "USER_EMAIL_DUPLICATE",
            "A user with this email already exists.",
        ) from exc

    await db.refresh(user)
    return user

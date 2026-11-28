"""Admin user management business logic."""

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.security import hash_password
from app.errors import AppError
from app.models.enums import AuditAction, UserRole
from app.models.user import User
from app.repositories.contract_repository import escape_like
from app.schemas.auth import UserCreate, UserUpdate
from app.services.audit_service import record_audit_event
from app.services.concurrency_service import check_expected_version


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _check_email_unique(
    db: Session,
    *,
    email: str,
    exclude_id: uuid.UUID | None = None,
) -> None:
    stmt = select(User.id).where(func.lower(User.email) == email.lower())
    if exclude_id is not None:
        stmt = stmt.where(User.id != exclude_id)
    if db.scalar(stmt) is not None:
        raise AppError(
            409,
            "USER_EMAIL_DUPLICATE",
            "A user with this email already exists.",
        )


def list_users(
    db: Session,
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

    total = db.scalar(select(func.count(User.id)).where(*filters)) or 0
    items = list(
        db.scalars(
            select(User)
            .where(*filters)
            .order_by(User.active.desc(), User.full_name.asc(), User.email.asc())
            .offset((page - 1) * size)
            .limit(size)
        ).all()
    )
    return items, int(total)


def get_user(db: Session, user_id: uuid.UUID) -> User:
    """Return a user by ID or raise 404 USER_NOT_FOUND."""
    user = db.get(User, user_id)
    if user is None:
        raise AppError(404, "USER_NOT_FOUND", "User not found.")
    return user


def create_user(
    db: Session,
    payload: UserCreate,
    actor: User,
    *,
    commit: bool = True,
) -> User:
    """Create a new internal user and record USER_CREATED."""
    email = _normalize_email(str(payload.email))
    _check_email_unique(db, email=email)

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        role=payload.role,
        department=payload.department,
        password_hash=hash_password(payload.password),
        active=payload.active,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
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
    db.flush()
    if commit:
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise AppError(
                409,
                "USER_EMAIL_DUPLICATE",
                "A user with this email already exists.",
            ) from exc
        db.refresh(user)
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


def _apply_user_updates(user: User, updates: dict[str, object]) -> list[str]:
    changed_fields: list[str] = []
    if "password" in updates:
        user.password_hash = hash_password(str(updates.pop("password")))
        changed_fields.append("password")

    for field, val in updates.items():
        if getattr(user, field) != val:
            setattr(user, field, val)
            changed_fields.append(field)
    return changed_fields


def update_user(
    db: Session,
    user_id: uuid.UUID,
    payload: UserUpdate,
    actor: User,
    *,
    expected_version: int | None = None,
    commit: bool = True,
) -> User:
    """Partially update a user's profile, role, active state, or password."""
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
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
        _check_email_unique(db, email=updates["email"], exclude_id=user.id)

    changed_fields = _apply_user_updates(user, updates)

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
        db.flush()
        if commit:
            db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            409,
            "USER_EMAIL_DUPLICATE",
            "A user with this email already exists.",
        ) from exc

    if commit:
        db.refresh(user)
    return user

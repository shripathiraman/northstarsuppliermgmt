"""Notification and email log persistence with BR-7 visibility on every read (ADR-0001, ADR-0004)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.models import Contract
from app.contracts.repository import visibility_predicate
from app.core.enums import UserRole
from app.notifications.models import EmailLog, Notification
from app.users.models import User


async def insert_notification(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    contract_id: uuid.UUID | None,
    event_type: str,
    title: str,
    body: str,
    dedupe_key: str,
) -> bool:
    """Insert a notification unless (user_id, dedupe_key) exists; return True when inserted."""
    stmt = (
        insert(Notification)
        .values(
            user_id=user_id,
            contract_id=contract_id,
            event_type=event_type,
            title=title,
            body=body,
            dedupe_key=dedupe_key,
            created_at=func.clock_timestamp(),
        )
        .on_conflict_do_nothing(constraint="uq_notifications_user_dedupe")
        .returning(Notification.id)
    )
    return (await db.scalar(stmt)) is not None


async def insert_email_log(
    db: AsyncSession,
    *,
    to_user_id: uuid.UUID,
    to_email: str,
    subject: str,
    body_preview: str,
    contract_id: uuid.UUID | None,
    event_type: str,
    dedupe_key: str,
) -> bool:
    """Insert a SIMULATED email log row unless (to_user_id, dedupe_key) exists."""
    stmt = (
        insert(EmailLog)
        .values(
            to_user_id=to_user_id,
            to_email=to_email,
            subject=subject,
            body_preview=body_preview,
            contract_id=contract_id,
            event_type=event_type,
            dedupe_key=dedupe_key,
            created_at=func.clock_timestamp(),
        )
        .on_conflict_do_nothing(constraint="uq_email_log_user_dedupe")
        .returning(EmailLog.id)
    )
    return (await db.scalar(stmt)) is not None


def _visible_contract_or_none(user: User):
    """Rows without a contract pass; rows with one require the contract to be visible."""
    return or_(Notification.contract_id.is_(None), visibility_predicate(user))


def _notification_row_select():
    return (
        select(
            Notification.id,
            Notification.contract_id,
            Contract.contract_ref,
            Contract.title.label("contract_title"),
            Notification.event_type,
            Notification.title,
            Notification.body,
            Notification.read_at,
            Notification.version,
            Notification.created_at,
        )
        .select_from(Notification)
        .outerjoin(Contract, Notification.contract_id == Contract.id)
    )


async def get_notification_row(db: AsyncSession, notification_id: uuid.UUID) -> dict:
    """Load one notification in the list-row shape (caller has already checked access)."""
    row = (
        await db.execute(_notification_row_select().where(Notification.id == notification_id))
    ).mappings().one()
    return dict(row)


async def list_notifications(
    db: AsyncSession,
    user: User,
    *,
    unread_only: bool = False,
    page: int = 1,
    size: int = 20,
) -> tuple[list[dict], int, int]:
    """Return (items, total, unread_count) for the user's visible notifications, newest first."""
    base_filters = [Notification.user_id == user.id, _visible_contract_or_none(user)]
    filters = [*base_filters]
    if unread_only:
        filters.append(Notification.read_at.is_(None))

    def _count_stmt(where):
        return (
            select(func.count(Notification.id))
            .select_from(Notification)
            .outerjoin(Contract, Notification.contract_id == Contract.id)
            .where(*where)
        )

    total = int(await db.scalar(_count_stmt(filters)) or 0)
    unread = int(
        await db.scalar(_count_stmt([*base_filters, Notification.read_at.is_(None)])) or 0
    )

    stmt = (
        _notification_row_select()
        .where(*filters)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .offset((page - 1) * size)
        .limit(size)
    )
    rows = [dict(r) for r in (await db.execute(stmt)).mappings().all()]
    return rows, total, unread


async def get_visible_notification(
    db: AsyncSession, user: User, notification_id: uuid.UUID, *, for_update: bool = False
) -> Notification | None:
    """Fetch the user's own notification only if its contract (if any) is still visible."""
    stmt = (
        select(Notification)
        .outerjoin(Contract, Notification.contract_id == Contract.id)
        .where(
            Notification.id == notification_id,
            Notification.user_id == user.id,
            _visible_contract_or_none(user),
        )
    )
    if for_update:
        stmt = stmt.with_for_update(of=Notification)
    return await db.scalar(stmt)


async def notification_exists(db: AsyncSession, notification_id: uuid.UUID) -> bool:
    """True when a notification with this id exists (for PERMISSION_DENIED auditing)."""
    return (
        await db.scalar(select(Notification.id).where(Notification.id == notification_id))
    ) is not None


async def mark_all_read(db: AsyncSession, user: User) -> int:
    """Mark every visible unread notification of the user read; return the number updated."""
    visible_ids = (
        select(Notification.id)
        .outerjoin(Contract, Notification.contract_id == Contract.id)
        .where(
            Notification.user_id == user.id,
            Notification.read_at.is_(None),
            _visible_contract_or_none(user),
        )
    )
    result = await db.execute(
        update(Notification)
        .where(Notification.id.in_(visible_ids))
        .values(read_at=datetime.now(UTC), version=Notification.version + 1)
        .execution_options(synchronize_session=False)
    )
    return int(result.rowcount or 0)


async def list_email_log(
    db: AsyncSession,
    user: User,
    *,
    page: int = 1,
    size: int = 25,
) -> tuple[list[dict], int]:
    """Admin sees every email; others see only their own, always under contract visibility."""
    filters = [or_(EmailLog.contract_id.is_(None), visibility_predicate(user))]
    if user.role != UserRole.ADMIN:
        filters.append(EmailLog.to_user_id == user.id)

    total = int(
        await db.scalar(
            select(func.count(EmailLog.id))
            .select_from(EmailLog)
            .outerjoin(Contract, EmailLog.contract_id == Contract.id)
            .where(*filters)
        )
        or 0
    )
    stmt = (
        select(
            EmailLog.id,
            EmailLog.to_user_id,
            EmailLog.to_email,
            EmailLog.subject,
            EmailLog.body_preview,
            EmailLog.contract_id,
            Contract.contract_ref,
            EmailLog.event_type,
            EmailLog.status,
            EmailLog.dedupe_key,
            EmailLog.created_at,
        )
        .select_from(EmailLog)
        .outerjoin(Contract, EmailLog.contract_id == Contract.id)
        .where(*filters)
        .order_by(EmailLog.created_at.desc(), EmailLog.id.desc())
        .offset((page - 1) * size)
        .limit(size)
    )
    rows = [dict(r) for r in (await db.execute(stmt)).mappings().all()]
    return rows, total

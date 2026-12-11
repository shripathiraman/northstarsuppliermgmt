"""In-app notification and simulated email log routes (CC-03)."""

import uuid

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, require_role
from app.core.concurrency import format_etag, parse_if_match
from app.core.database import get_db
from app.core.enums import UserRole
from app.core.schemas import PaginatedResponse
from app.notifications import repository
from app.notifications import service as notification_service
from app.notifications.schemas import (
    EmailLogOut,
    NotificationListOut,
    NotificationOut,
    ReadAllOut,
    ReminderRunOut,
)
from app.users.models import User

router = APIRouter(prefix="/notifications", tags=["Notifications"])
email_log_router = APIRouter(prefix="/email-log", tags=["Notifications"])

REMINDER_ROLES = require_role(UserRole.PROCUREMENT, UserRole.ADMIN)


@router.get("", response_model=NotificationListOut)
async def list_notifications(
    unread_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationListOut:
    """List the signed-in user's notifications (newest first) with the unread count."""
    items, total, unread = await repository.list_notifications(
        db, current_user, unread_only=unread_only, page=page, size=size
    )
    return NotificationListOut(
        items=[NotificationOut.model_validate(i) for i in items],
        page=page,
        size=size,
        total=total,
        unread_count=unread,
    )


@router.post("/read-all", response_model=ReadAllOut)
async def read_all_notifications(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReadAllOut:
    """Mark every visible unread notification of the signed-in user as read."""
    updated = await notification_service.mark_all_read(db, current_user)
    await db.commit()
    return ReadAllOut(updated=updated)


@router.post("/run-reminders", response_model=ReminderRunOut)
async def run_reminders(
    current_user: User = Depends(REMINDER_ROLES),
    db: AsyncSession = Depends(get_db),
) -> ReminderRunOut:
    """Create due 90/60/30 reminders and Monday escalations (idempotent; PROCUREMENT, ADMIN)."""
    summary = await notification_service.run_reminders(db, current_user)
    await db.commit()
    return ReminderRunOut(**summary)


@router.post("/{notification_id}/read", response_model=NotificationOut)
async def read_notification(
    notification_id: uuid.UUID,
    request: Request,
    response: Response,
    if_match: str | None = Header(default=None, alias="If-Match"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationOut:
    """Mark one notification as read (requires If-Match with the current version)."""
    notification = await notification_service.mark_read(
        db,
        current_user,
        notification_id,
        expected_version=parse_if_match(if_match),
        path=request.url.path,
    )
    await db.commit()
    out = NotificationOut.model_validate(
        await repository.get_notification_row(db, notification.id)
    )
    response.headers["ETag"] = format_etag(out.version)
    return out


@email_log_router.get("", response_model=PaginatedResponse[EmailLogOut])
async def list_email_log(
    page: int = Query(default=1, ge=1),
    size: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[EmailLogOut]:
    """Simulated email log: Admin sees all visible rows, other users only their own."""
    items, total = await repository.list_email_log(db, current_user, page=page, size=size)
    return PaginatedResponse[EmailLogOut](
        items=[EmailLogOut.model_validate(i) for i in items],
        page=page,
        size=size,
        total=total,
    )

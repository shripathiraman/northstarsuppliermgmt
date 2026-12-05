"""Notification and email log response schemas."""

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel

from app.core.schemas import OrmSchema, PaginatedResponse

NotificationEventType = Literal[
    "APPROVAL_ASSIGNED",
    "CONTRACT_RETURNED",
    "NOTICE_REMINDER_90",
    "NOTICE_REMINDER_60",
    "NOTICE_REMINDER_30",
    "ESCALATION",
    "RENEWAL_REVIEW_ASSIGNED",
    "RENEWAL_REVIEW_RETURNED",
    "RENEWAL_REVIEWS_DONE",
    "RENEWAL_DECIDED",
    "RENEWAL_ESCALATED",
    "REVIEW_CYCLE_SUBMITTED",
    "REVIEW_DUE_SOON",
    "REVIEW_STEP_DECIDED",
    "REVIEW_STEP_DELEGATED",
    "REVIEW_ESCALATED",
    "COMPLIANCE_EXPIRING",
    "COMPLIANCE_EXPIRED",
]


class NotificationOut(OrmSchema):
    id: uuid.UUID
    contract_id: uuid.UUID | None = None
    contract_ref: str | None = None
    contract_title: str | None = None
    event_type: NotificationEventType
    title: str
    body: str
    read_at: datetime | None = None
    version: int
    created_at: datetime


class NotificationListOut(PaginatedResponse[NotificationOut]):
    unread_count: int


class ReadAllOut(BaseModel):
    updated: int


class ReminderRunOut(BaseModel):
    run_date: date
    is_monday: bool
    milestone_notifications: int
    escalation_notifications: int
    emails_logged: int
    duplicates_skipped: int


class EmailLogOut(OrmSchema):
    id: uuid.UUID
    to_user_id: uuid.UUID
    to_email: str
    subject: str
    body_preview: str
    contract_id: uuid.UUID | None = None
    contract_ref: str | None = None
    event_type: NotificationEventType
    status: Literal["SIMULATED"]
    dedupe_key: str
    created_at: datetime

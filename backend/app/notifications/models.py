"""Notification and EmailLog ORM models (CC-03, ADR-0010)."""

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    desc,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

EVENT_TYPES = (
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
    # CC-06 additions
    "REVIEW_CYCLE_SUBMITTED",
    "REVIEW_DUE_SOON",
    "REVIEW_STEP_DECIDED",
    "REVIEW_STEP_DELEGATED",
    "REVIEW_ESCALATED",
    # CC-08 additions
    "COMPLIANCE_EXPIRING",
    "COMPLIANCE_EXPIRED",
)
_EVENT_TYPE_CHECK = "event_type IN (" + ", ".join(f"'{e}'" for e in EVENT_TYPES) + ")"


class Notification(Base):
    """In-app notification for one recipient, deduplicated by (user_id, dedupe_key)."""

    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("user_id", "dedupe_key", name="uq_notifications_user_dedupe"),
        CheckConstraint(_EVENT_TYPE_CHECK, name="notification_event_type"),
        Index("ix_notifications_user_created", "user_id", desc("created_at")),
        {"schema": "northstar"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("northstar.users.id", ondelete="CASCADE"), nullable=False
    )
    contract_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("northstar.contracts.id", ondelete="CASCADE"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(String(1000), nullable=False)
    dedupe_key: Mapped[str] = mapped_column(String(200), nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    contract = relationship("Contract")


class EmailLog(Base):
    """Simulated outbound email (Q81: no real SMTP in V1)."""

    __tablename__ = "email_log"
    __table_args__ = (
        UniqueConstraint("to_user_id", "dedupe_key", name="uq_email_log_user_dedupe"),
        CheckConstraint(_EVENT_TYPE_CHECK, name="email_log_event_type"),
        CheckConstraint("status IN ('SIMULATED')", name="email_log_status"),
        Index("ix_email_log_created", desc("created_at")),
        Index("ix_email_log_to_user_created", "to_user_id", desc("created_at")),
        {"schema": "northstar"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    to_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("northstar.users.id", ondelete="CASCADE"), nullable=False
    )
    to_email: Mapped[str] = mapped_column(String(254), nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    body_preview: Mapped[str] = mapped_column(String(500), nullable=False)
    contract_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("northstar.contracts.id", ondelete="CASCADE"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="SIMULATED", server_default=text("'SIMULATED'")
    )
    dedupe_key: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    contract = relationship("Contract")

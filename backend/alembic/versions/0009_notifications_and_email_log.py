"""Add notifications and email_log tables plus REMINDERS_RUN / NOTIFICATION_READ audit actions.

Revision ID: 0009_notifications_email_log
Revises: 0008_contract_confidential
Create Date: 2026-11-29

CC-03 / ADR-0010: real in-app notifications and a simulated email log (Q76, Q81, OD-6).
(user_id, dedupe_key) / (to_user_id, dedupe_key) uniqueness makes reminder runs idempotent.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0009_notifications_email_log"
down_revision: str | Sequence[str] | None = "0008_contract_confidential"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EVENT_TYPE_CHECK = (
    "event_type IN ('APPROVAL_ASSIGNED', 'CONTRACT_RETURNED', 'NOTICE_REMINDER_90', "
    "'NOTICE_REMINDER_60', 'NOTICE_REMINDER_30', 'ESCALATION')"
)


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE northstar.audit_action ADD VALUE IF NOT EXISTS 'REMINDERS_RUN'")
        op.execute("ALTER TYPE northstar.audit_action ADD VALUE IF NOT EXISTS 'NOTIFICATION_READ'")

    op.create_table(
        "notifications",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("northstar.users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "contract_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("northstar.contracts.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("event_type", sa.String(40), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.String(1000), nullable=False),
        sa.Column("dedupe_key", sa.String(200), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("user_id", "dedupe_key", name="uq_notifications_user_dedupe"),
        sa.CheckConstraint(EVENT_TYPE_CHECK, name="ck_notifications_notification_event_type"),
        schema="northstar",
    )
    op.create_index(
        "ix_notifications_user_created",
        "notifications",
        ["user_id", sa.text("created_at DESC")],
        schema="northstar",
    )

    op.create_table(
        "email_log",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "to_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("northstar.users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("to_email", sa.String(254), nullable=False),
        sa.Column("subject", sa.String(200), nullable=False),
        sa.Column("body_preview", sa.String(500), nullable=False),
        sa.Column(
            "contract_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("northstar.contracts.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("event_type", sa.String(40), nullable=False),
        sa.Column(
            "status", sa.String(20), nullable=False, server_default=sa.text("'SIMULATED'")
        ),
        sa.Column("dedupe_key", sa.String(200), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("to_user_id", "dedupe_key", name="uq_email_log_user_dedupe"),
        sa.CheckConstraint(EVENT_TYPE_CHECK, name="ck_email_log_email_log_event_type"),
        sa.CheckConstraint("status IN ('SIMULATED')", name="ck_email_log_email_log_status"),
        schema="northstar",
    )
    op.create_index(
        "ix_email_log_created", "email_log", [sa.text("created_at DESC")], schema="northstar"
    )
    op.create_index(
        "ix_email_log_to_user_created",
        "email_log",
        ["to_user_id", sa.text("created_at DESC")],
        schema="northstar",
    )

    # Notifications are marked read (UPDATE); the email log is append-only like audit_events.
    op.execute("GRANT SELECT, INSERT, UPDATE ON northstar.notifications TO northstar_app")
    op.execute("GRANT SELECT, INSERT ON northstar.email_log TO northstar_app")


def downgrade() -> None:
    op.execute("REVOKE ALL PRIVILEGES ON northstar.email_log FROM northstar_app")
    op.execute("REVOKE ALL PRIVILEGES ON northstar.notifications FROM northstar_app")
    op.drop_index("ix_email_log_to_user_created", table_name="email_log", schema="northstar")
    op.drop_index("ix_email_log_created", table_name="email_log", schema="northstar")
    op.drop_table("email_log", schema="northstar")
    op.drop_index("ix_notifications_user_created", table_name="notifications", schema="northstar")
    op.drop_table("notifications", schema="northstar")
    # PostgreSQL enum value removal is not supported in place (see 0004).

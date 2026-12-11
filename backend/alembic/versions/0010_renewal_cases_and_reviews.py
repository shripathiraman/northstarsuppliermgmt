"""Add renewal_cases and renewal_reviews tables, renewal audit actions, and notification event types.

Revision ID: 0010_renewal_cases_reviews
Revises: 0009_notifications_email_log
Create Date: 2026-11-29

CC-04: Renewal workflow and version-bound renewal reviews.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0010_renewal_cases_reviews"
down_revision: str | Sequence[str] | None = "0009_notifications_email_log"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_EVENT_TYPE_CHECK = (
    "event_type IN ('APPROVAL_ASSIGNED', 'CONTRACT_RETURNED', 'NOTICE_REMINDER_90', "
    "'NOTICE_REMINDER_60', 'NOTICE_REMINDER_30', 'ESCALATION')"
)
NEW_EVENT_TYPE_CHECK = (
    "event_type IN ('APPROVAL_ASSIGNED', 'CONTRACT_RETURNED', 'NOTICE_REMINDER_90', "
    "'NOTICE_REMINDER_60', 'NOTICE_REMINDER_30', 'ESCALATION', "
    "'RENEWAL_REVIEW_ASSIGNED', 'RENEWAL_REVIEW_RETURNED', 'RENEWAL_REVIEWS_DONE', 'RENEWAL_DECIDED')"
)

RENEWAL_AUDIT_ACTIONS = (
    "RENEWAL_STARTED",
    "RENEWAL_REVIEWERS_ASSIGNED",
    "RENEWAL_REVIEW_DECIDED",
    "RENEWAL_RESUBMITTED",
    "RENEWAL_RECOMMENDED",
    "RENEWAL_DECIDED",
    "RENEWAL_NOTICE_RECORDED",
    "RENEWAL_CANCELLED",
)


def upgrade() -> None:
    with op.get_context().autocommit_block():
        for action in RENEWAL_AUDIT_ACTIONS:
            op.execute(f"ALTER TYPE northstar.audit_action ADD VALUE IF NOT EXISTS '{action}'")

    op.drop_constraint(
        "ck_notifications_ck_notifications_notification_event_type",
        "notifications",
        schema="northstar",
    )
    op.execute(
        f"ALTER TABLE northstar.notifications "
        f"ADD CONSTRAINT ck_notifications_ck_notifications_notification_event_type "
        f"CHECK ({NEW_EVENT_TYPE_CHECK})"
    )
    op.drop_constraint(
        "ck_email_log_ck_email_log_email_log_event_type",
        "email_log",
        schema="northstar",
    )
    op.execute(
        f"ALTER TABLE northstar.email_log "
        f"ADD CONSTRAINT ck_email_log_ck_email_log_email_log_event_type "
        f"CHECK ({NEW_EVENT_TYPE_CHECK})"
    )

    op.create_table(
        "renewal_cases",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "contract_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("northstar.contracts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(20),
            nullable=False,
            server_default=sa.text("'OPEN'"),
        ),
        sa.Column(
            "started_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("northstar.users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("recommendation", sa.String(20), nullable=True),
        sa.Column("recommendation_reason", sa.Text(), nullable=True),
        sa.Column(
            "recommended_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("northstar.users.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("recommended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision", sa.String(20), nullable=True),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column(
            "decided_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("northstar.users.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("new_expiry_date", sa.Date(), nullable=True),
        sa.Column("new_notice_period_days", sa.Integer(), nullable=True),
        sa.Column("notice_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notice_method", sa.String(20), nullable=True),
        sa.Column("notice_reference", sa.String(200), nullable=True),
        sa.Column("notice_on_time", sa.Boolean(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "status IN ('OPEN', 'IN_REVIEW', 'DECIDED', 'CANCELLED')",
            name="ck_renewal_cases_renewal_case_status",
        ),
        sa.CheckConstraint(
            "recommendation IS NULL OR recommendation IN ('RENEW', 'RENEGOTIATE', 'TERMINATE')",
            name="ck_renewal_cases_renewal_case_recommendation",
        ),
        sa.CheckConstraint(
            "decision IS NULL OR decision IN ('RENEW', 'RENEGOTIATE', 'TERMINATE')",
            name="ck_renewal_cases_renewal_case_decision",
        ),
        sa.CheckConstraint(
            "notice_method IS NULL OR notice_method IN ('EMAIL', 'LETTER', 'PORTAL')",
            name="ck_renewal_cases_renewal_case_notice_method",
        ),
        schema="northstar",
    )
    op.create_index(
        "uq_renewal_cases_one_open_per_contract",
        "renewal_cases",
        ["contract_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('OPEN', 'IN_REVIEW')"),
        schema="northstar",
    )
    op.create_index(
        "ix_renewal_cases_contract_id",
        "renewal_cases",
        ["contract_id"],
        schema="northstar",
    )

    op.create_table(
        "renewal_reviews",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "renewal_case_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("northstar.renewal_cases.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "reviewer_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("northstar.users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "reviewer_role",
            postgresql.ENUM(
                "PROCUREMENT",
                "LEGAL",
                "FINANCE",
                "SECURITY",
                name="approver_role",
                schema="northstar",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(
                "PENDING",
                "IN_REVIEW",
                "DONE",
                "RETURNED",
                name="approval_status",
                schema="northstar",
                create_type=False,
            ),
            nullable=False,
            server_default=sa.text("'PENDING'"),
        ),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column(
            "contract_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("northstar.contract_versions.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "renewal_case_id",
            "reviewer_user_id",
            name="uq_renewal_reviews_case_reviewer",
        ),
        schema="northstar",
    )

    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON northstar.renewal_cases TO northstar_app"
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON northstar.renewal_reviews TO northstar_app"
    )


def downgrade() -> None:
    op.execute("REVOKE ALL PRIVILEGES ON northstar.renewal_reviews FROM northstar_app")
    op.execute("REVOKE ALL PRIVILEGES ON northstar.renewal_cases FROM northstar_app")
    op.drop_table("renewal_reviews", schema="northstar")
    op.drop_index("ix_renewal_cases_contract_id", table_name="renewal_cases", schema="northstar")
    op.drop_index(
        "uq_renewal_cases_one_open_per_contract",
        table_name="renewal_cases",
        schema="northstar",
    )
    op.drop_table("renewal_cases", schema="northstar")

    op.drop_constraint(
        "ck_email_log_ck_email_log_email_log_event_type",
        "email_log",
        schema="northstar",
    )
    op.execute(
        f"ALTER TABLE northstar.email_log "
        f"ADD CONSTRAINT ck_email_log_ck_email_log_email_log_event_type "
        f"CHECK ({OLD_EVENT_TYPE_CHECK})"
    )
    op.drop_constraint(
        "ck_notifications_ck_notifications_notification_event_type",
        "notifications",
        schema="northstar",
    )
    op.execute(
        f"ALTER TABLE northstar.notifications "
        f"ADD CONSTRAINT ck_notifications_ck_notifications_notification_event_type "
        f"CHECK ({OLD_EVENT_TYPE_CHECK})"
    )
    # PostgreSQL enum value removal is not supported in place (see 0004).

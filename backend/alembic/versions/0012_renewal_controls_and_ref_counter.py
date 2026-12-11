"""Add renewal review due_date, resubmit_count, last_return_reasons, RENEWAL_ESCALATED, and contract_ref_counters.

Revision ID: 0012_renewal_controls_ref
Revises: 0011_renewal_amendment_terms
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0012_renewal_controls_ref"
down_revision: str | Sequence[str] | None = "0011_renewal_amendment_terms"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "northstar"


def upgrade() -> None:
    op.execute(
        f"ALTER TYPE {SCHEMA}.audit_action ADD VALUE IF NOT EXISTS 'RENEWAL_ESCALATED'"
    )
    op.execute(
        f"ALTER TABLE {SCHEMA}.notifications "
        "DROP CONSTRAINT IF EXISTS ck_notifications_ck_notifications_notification_event_type"
    )
    op.execute(
        f"ALTER TABLE {SCHEMA}.notifications "
        "DROP CONSTRAINT IF EXISTS ck_notifications_notification_event_type"
    )
    op.execute(
        f"ALTER TABLE {SCHEMA}.notifications "
        "ADD CONSTRAINT ck_notifications_ck_notifications_notification_event_type "
        "CHECK (event_type IN ('APPROVAL_ASSIGNED', 'CONTRACT_RETURNED', 'NOTICE_REMINDER_90', "
        "'NOTICE_REMINDER_60', 'NOTICE_REMINDER_30', 'ESCALATION', "
        "'RENEWAL_REVIEW_ASSIGNED', 'RENEWAL_REVIEW_RETURNED', 'RENEWAL_REVIEWS_DONE', "
        "'RENEWAL_DECIDED', 'RENEWAL_ESCALATED'))"
    )
    op.execute(
        f"ALTER TABLE {SCHEMA}.email_log "
        "DROP CONSTRAINT IF EXISTS ck_email_log_ck_email_log_email_log_event_type"
    )
    op.execute(
        f"ALTER TABLE {SCHEMA}.email_log "
        "DROP CONSTRAINT IF EXISTS ck_email_log_email_log_event_type"
    )
    op.execute(
        f"ALTER TABLE {SCHEMA}.email_log "
        "ADD CONSTRAINT ck_email_log_ck_email_log_email_log_event_type "
        "CHECK (event_type IN ('APPROVAL_ASSIGNED', 'CONTRACT_RETURNED', 'NOTICE_REMINDER_90', "
        "'NOTICE_REMINDER_60', 'NOTICE_REMINDER_30', 'ESCALATION', "
        "'RENEWAL_REVIEW_ASSIGNED', 'RENEWAL_REVIEW_RETURNED', 'RENEWAL_REVIEWS_DONE', "
        "'RENEWAL_DECIDED', 'RENEWAL_ESCALATED'))"
    )

    op.add_column(
        "renewal_reviews",
        sa.Column("due_date", sa.Date(), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "renewal_cases",
        sa.Column(
            "resubmit_count",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        schema=SCHEMA,
    )
    op.add_column(
        "renewal_cases",
        sa.Column(
            "last_return_reasons",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        schema=SCHEMA,
    )

    op.create_table(
        "contract_ref_counters",
        sa.Column("year", sa.Integer(), primary_key=True),
        sa.Column("last_seq", sa.Integer(), nullable=False, server_default="0"),
        schema=SCHEMA,
    )
    op.execute(
        f"GRANT SELECT, INSERT, UPDATE ON TABLE {SCHEMA}.contract_ref_counters TO northstar_app"
    )
    # Seed counters from actual persisted contracts so gaps from rolled-back sequences are not carried forward.
    op.execute(
        f"""
        INSERT INTO {SCHEMA}.contract_ref_counters (year, last_seq)
        SELECT
            CAST(SPLIT_PART(contract_ref, '-', 2) AS INTEGER) AS yr,
            MAX(CAST(SPLIT_PART(contract_ref, '-', 3) AS INTEGER)) AS max_seq
        FROM {SCHEMA}.contracts
        WHERE contract_ref ~ '^NS-[0-9]{{4}}-[0-9]+$'
        GROUP BY yr
        ON CONFLICT (year) DO UPDATE
        SET last_seq = GREATEST({SCHEMA}.contract_ref_counters.last_seq, EXCLUDED.last_seq)
        """
    )


def downgrade() -> None:
    op.drop_table("contract_ref_counters", schema=SCHEMA)
    op.drop_column("renewal_cases", "last_return_reasons", schema=SCHEMA)
    op.drop_column("renewal_cases", "resubmit_count", schema=SCHEMA)
    op.drop_column("renewal_reviews", "due_date", schema=SCHEMA)

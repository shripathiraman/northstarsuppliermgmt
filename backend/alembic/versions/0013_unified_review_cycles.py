"""CC-06 – Unified review cycle tables, enums, uplift/auto_renewal fields, C1-C8 backfill.

Revision ID: 0013_unified_review_cycles
Revises: 0012_renewal_controls_ref
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0013_unified_review_cycles"
down_revision: str | Sequence[str] | None = "0012_renewal_controls_ref"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "northstar"

_NOTIFICATION_EVENT_TYPES = (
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
)

_NOTIFICATION_CHECK = (
    "event_type IN ('" + "', '".join(_NOTIFICATION_EVENT_TYPES) + "')"
)


def upgrade() -> None:
    # ------------------------------------------------------------------
    # 1. New PG enum types
    # ------------------------------------------------------------------
    op.execute(
        f"CREATE TYPE {SCHEMA}.review_cycle_purpose "
        "AS ENUM ('INITIAL_APPROVAL', 'AMENDMENT', 'RENEWAL')"
    )
    op.execute(
        f"CREATE TYPE {SCHEMA}.review_cycle_status "
        "AS ENUM ('OPEN', 'IN_REVIEW', 'APPROVED', 'RETURNED', 'REJECTED')"
    )
    op.execute(
        f"CREATE TYPE {SCHEMA}.review_step_status "
        "AS ENUM ('PENDING', 'IN_REVIEW', 'APPROVED', 'RETURNED', 'REJECTED', 'SKIPPED')"
    )
    op.execute(
        f"CREATE TYPE {SCHEMA}.review_step_decision "
        "AS ENUM ('APPROVE', 'RETURN', 'REJECT')"
    )
    op.execute(
        f"CREATE TYPE {SCHEMA}.review_decision_category "
        "AS ENUM ('PRICING', 'LEGAL_TERMS', 'SECURITY_COMPLIANCE', 'MISSING_INFORMATION', 'OTHER')"
    )

    # ------------------------------------------------------------------
    # 2. Extend audit_action enum
    # ------------------------------------------------------------------
    for value in (
        "REVIEW_CYCLE_CREATED",
        "REVIEW_CYCLE_SUBMITTED",
        "REVIEW_STEP_DECIDED",
        "REVIEW_STEP_DELEGATED",
        "REVIEW_CYCLE_RESUBMITTED",
        "REVIEW_RENEWAL_DECIDED",
        "REVIEW_NOTICE_RECORDED",
    ):
        op.execute(
            f"ALTER TYPE {SCHEMA}.audit_action ADD VALUE IF NOT EXISTS '{value}'"
        )

    # ------------------------------------------------------------------
    # 3. Add uplift + auto_renewal to contracts
    # ------------------------------------------------------------------
    op.add_column(
        "contracts",
        sa.Column("uplift", sa.String(100), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "contracts",
        sa.Column(
            "auto_renewal",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        schema=SCHEMA,
    )

    # ------------------------------------------------------------------
    # 4. Create review_cycles table
    # ------------------------------------------------------------------
    op.create_table(
        "review_cycles",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "contract_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.contracts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("round_no", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("current_round", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "purpose",
            sa.Enum(
                "INITIAL_APPROVAL",
                "AMENDMENT",
                "RENEWAL",
                name="review_cycle_purpose",
                schema=SCHEMA,
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "OPEN",
                "IN_REVIEW",
                "APPROVED",
                "RETURNED",
                "REJECTED",
                name="review_cycle_status",
                schema=SCHEMA,
                create_type=False,
            ),
            nullable=False,
            server_default="OPEN",
        ),
        sa.Column(
            "contract_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.contract_versions.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "baseline_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.contract_versions.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "submitted_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("proposed_value", sa.Numeric(14, 2), nullable=True),
        sa.Column("proposed_currency", sa.String(3), nullable=True),
        sa.Column("proposed_start_date", sa.Date(), nullable=True),
        sa.Column("proposed_expiry_date", sa.Date(), nullable=True),
        sa.Column("proposed_notice_period_days", sa.Integer(), nullable=True),
        sa.Column("proposed_uplift", sa.String(100), nullable=True),
        sa.Column("proposed_auto_renewal", sa.Boolean(), nullable=True),
        sa.Column("change_summary", sa.Text(), nullable=True),
        sa.Column("renewal_decision", sa.String(20), nullable=True),
        sa.Column("renewal_decision_reason", sa.Text(), nullable=True),
        sa.Column(
            "renewal_decided_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("renewal_decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("new_expiry_date", sa.Date(), nullable=True),
        sa.Column("new_notice_period_days", sa.Integer(), nullable=True),
        sa.Column("notice_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notice_method", sa.String(20), nullable=True),
        sa.Column("notice_reference", sa.String(200), nullable=True),
        sa.Column("notice_on_time", sa.Boolean(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint(
            "contract_id", "round_no", name="uq_review_cycles_contract_round_no"
        ),
        sa.CheckConstraint(
            "purpose IN ('INITIAL_APPROVAL', 'AMENDMENT', 'RENEWAL')",
            name="ck_review_cycles_purpose",
        ),
        sa.CheckConstraint(
            "status IN ('OPEN', 'IN_REVIEW', 'APPROVED', 'RETURNED', 'REJECTED')",
            name="ck_review_cycles_status",
        ),
        sa.CheckConstraint("round_no >= 1", name="ck_review_cycles_round_no_positive"),
        sa.CheckConstraint(
            "current_round >= 1", name="ck_review_cycles_current_round_positive"
        ),
        sa.CheckConstraint(
            "renewal_decision IS NULL OR renewal_decision IN ('RENEW', 'RENEGOTIATE', 'TERMINATE')",
            name="ck_review_cycles_renewal_decision",
        ),
        sa.CheckConstraint(
            "notice_method IS NULL OR notice_method IN ('EMAIL', 'LETTER', 'PORTAL')",
            name="ck_review_cycles_notice_method",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "uq_review_cycles_one_active_per_contract",
        "review_cycles",
        ["contract_id"],
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("status IN ('OPEN', 'IN_REVIEW', 'RETURNED')"),
    )
    op.create_index(
        "ix_review_cycles_contract_id",
        "review_cycles",
        ["contract_id"],
        schema=SCHEMA,
    )
    op.execute(
        f"GRANT SELECT, INSERT, UPDATE ON TABLE {SCHEMA}.review_cycles TO northstar_app"
    )

    # ------------------------------------------------------------------
    # 5. Create review_steps table
    # ------------------------------------------------------------------
    op.create_table(
        "review_steps",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "cycle_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.review_cycles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "role",
            sa.Enum(
                "PROCUREMENT",
                "LEGAL",
                "FINANCE",
                "SECURITY",
                name="approver_role",
                schema=SCHEMA,
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "PENDING",
                "IN_REVIEW",
                "APPROVED",
                "RETURNED",
                "REJECTED",
                "SKIPPED",
                name="review_step_status",
                schema=SCHEMA,
                create_type=False,
            ),
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column(
            "reviewer_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column(
            "checklist",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            "decision",
            sa.Enum(
                "APPROVE",
                "RETURN",
                "REJECT",
                name="review_step_decision",
                schema=SCHEMA,
                create_type=False,
            ),
            nullable=True,
        ),
        sa.Column(
            "decision_category",
            sa.Enum(
                "PRICING",
                "LEGAL_TERMS",
                "SECURITY_COMPLIANCE",
                "MISSING_INFORMATION",
                "OTHER",
                name="review_decision_category",
                schema=SCHEMA,
                create_type=False,
            ),
            nullable=True,
        ),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column("owner_response", sa.Text(), nullable=True),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "delegated_from_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("delegated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("cycle_id", "role", name="uq_review_steps_cycle_role"),
        sa.UniqueConstraint("cycle_id", "sequence", name="uq_review_steps_cycle_sequence"),
        sa.CheckConstraint("sequence >= 1", name="ck_review_steps_sequence_positive"),
        sa.CheckConstraint(
            "role IN ('LEGAL', 'FINANCE', 'SECURITY', 'PROCUREMENT')",
            name="ck_review_steps_role",
        ),
        sa.CheckConstraint(
            "status IN ('PENDING', 'IN_REVIEW', 'APPROVED', 'RETURNED', 'REJECTED', 'SKIPPED')",
            name="ck_review_steps_status",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_review_steps_cycle_id",
        "review_steps",
        ["cycle_id"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_review_steps_reviewer_in_review",
        "review_steps",
        ["reviewer_user_id", "status"],
        schema=SCHEMA,
        postgresql_where=sa.text("status = 'IN_REVIEW'"),
    )
    op.execute(
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE {SCHEMA}.review_steps TO northstar_app"
    )

    # ------------------------------------------------------------------
    # 6. Create review_round_events table
    # ------------------------------------------------------------------
    op.create_table(
        "review_round_events",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "cycle_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.review_cycles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("round_no", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column(
            "actor_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("step_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "role",
            sa.Enum(
                "PROCUREMENT",
                "LEGAL",
                "FINANCE",
                "SECURITY",
                name="approver_role",
                schema=SCHEMA,
                create_type=False,
            ),
            nullable=True,
        ),
        sa.Column("decision", sa.String(20), nullable=True),
        sa.Column("decision_category", sa.String(50), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("owner_response", sa.Text(), nullable=True),
        sa.Column("version_no", sa.Integer(), nullable=True),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "round_no >= 1", name="ck_review_round_events_round_no_positive"
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_review_round_events_cycle_round",
        "review_round_events",
        ["cycle_id", "round_no"],
        schema=SCHEMA,
    )
    op.execute(
        f"GRANT SELECT, INSERT ON TABLE {SCHEMA}.review_round_events TO northstar_app"
    )

    # ------------------------------------------------------------------
    # 7. Update notification event-type check constraints
    # ------------------------------------------------------------------
    for table in ("notifications", "email_log"):
        for drop_name in (
            f"ck_{table}_ck_{table}_{table}_event_type",
            f"ck_{table}_ck_{table}_notification_event_type",
            f"ck_{table}_ck_{table}_email_log_event_type",
            f"ck_{table}_{table}_notification_event_type",
            f"ck_{table}_{table}_email_log_event_type",
            f"ck_{table}_notification_event_type",
            f"ck_{table}_email_log_event_type",
        ):
            op.execute(f"ALTER TABLE {SCHEMA}.{table} DROP CONSTRAINT IF EXISTS {drop_name}")
        cname = (
            f"ck_{table}_notification_event_type"
            if table == "notifications"
            else f"ck_{table}_email_log_event_type"
        )
        op.execute(
            f"ALTER TABLE {SCHEMA}.{table} "
            f"ADD CONSTRAINT {cname} CHECK ({_NOTIFICATION_CHECK})"
        )

    # ------------------------------------------------------------------
    # 8. Backfill contract_approvals → review_cycles / review_steps
    # ------------------------------------------------------------------
    op.execute(
        f"""
        INSERT INTO {SCHEMA}.review_cycles (
            id, contract_id, round_no, current_round, purpose, status,
            contract_version_id, baseline_version_id,
            created_by, submitted_by, submitted_at, closed_at,
            version, created_at, updated_at
        )
        SELECT
            gen_random_uuid(),
            ca.contract_id,
            1,
            1,
            'INITIAL_APPROVAL'::{SCHEMA}.review_cycle_purpose,
            CASE c.status
                WHEN 'IN_REVIEW'  THEN 'IN_REVIEW'
                WHEN 'APPROVED'   THEN 'APPROVED'
                WHEN 'SIGNED'     THEN 'APPROVED'
                WHEN 'ACTIVE'     THEN 'APPROVED'
                WHEN 'TERMINATED' THEN 'APPROVED'
                ELSE 'OPEN'
            END::{SCHEMA}.review_cycle_status,
            (SELECT id FROM {SCHEMA}.contract_versions
             WHERE contract_id = ca.contract_id
             ORDER BY version_no DESC LIMIT 1),
            (SELECT id FROM {SCHEMA}.contract_versions
             WHERE contract_id = ca.contract_id
               AND version_status = 'APPROVED'
             ORDER BY version_no ASC LIMIT 1),
            COALESCE(c.created_by_user_id, c.owner_user_id),
            CASE WHEN c.status <> 'DRAFT' THEN COALESCE(c.created_by_user_id, c.owner_user_id) ELSE NULL END,
            CASE WHEN c.status <> 'DRAFT' THEN MIN(ca.created_at) ELSE NULL END,
            CASE WHEN c.status IN ('APPROVED','SIGNED','ACTIVE','TERMINATED')
                 THEN MAX(ca.updated_at)
                 ELSE NULL
            END,
            1,
            MIN(ca.created_at),
            MAX(ca.updated_at)
        FROM {SCHEMA}.contract_approvals ca
        JOIN {SCHEMA}.contracts c ON c.id = ca.contract_id
        GROUP BY ca.contract_id, c.status, c.owner_user_id, c.created_by_user_id
        """
    )

    op.execute(
        f"""
        INSERT INTO {SCHEMA}.review_steps (
            id, cycle_id, role, sequence, status,
            reviewer_user_id, due_date, decided_at, decision,
            created_at, updated_at
        )
        SELECT
            gen_random_uuid(),
            rc.id,
            latest.approver_role,
            ROW_NUMBER() OVER (PARTITION BY rc.id ORDER BY latest.sequence ASC),
            CASE latest.status
                WHEN 'DONE'      THEN 'APPROVED'
                WHEN 'RETURNED'  THEN 'RETURNED'
                WHEN 'IN_REVIEW' THEN 'IN_REVIEW'
                ELSE 'PENDING'
            END::{SCHEMA}.review_step_status,
            latest.approver_user_id,
            latest.due_date,
            CASE latest.status WHEN 'DONE' THEN latest.updated_at ELSE NULL END,
            CASE latest.status WHEN 'DONE' THEN 'APPROVE'::{SCHEMA}.review_step_decision ELSE NULL END,
            latest.created_at,
            latest.updated_at
        FROM (
            SELECT DISTINCT ON (contract_id, approver_role)
                contract_id, approver_role, sequence, status,
                approver_user_id, due_date, created_at, updated_at
            FROM {SCHEMA}.contract_approvals
            ORDER BY contract_id, approver_role, sequence DESC
        ) latest
        JOIN {SCHEMA}.review_cycles rc
            ON rc.contract_id = latest.contract_id
           AND rc.purpose = 'INITIAL_APPROVAL'::{SCHEMA}.review_cycle_purpose
        """
    )

    # ------------------------------------------------------------------
    # 9. Backfill renewal_cases / renewal_reviews → review_cycles / review_steps
    # ------------------------------------------------------------------
    op.execute(
        f"""
        INSERT INTO {SCHEMA}.review_cycles (
            id, contract_id, round_no, current_round, purpose, status,
            contract_version_id, baseline_version_id,
            created_by, submitted_by, submitted_at, closed_at,
            proposed_value, proposed_currency, proposed_expiry_date,
            proposed_notice_period_days, change_summary,
            renewal_decision, renewal_decision_reason,
            renewal_decided_by, renewal_decided_at,
            new_expiry_date, new_notice_period_days,
            notice_sent_at, notice_method, notice_reference, notice_on_time,
            version, created_at, updated_at
        )
        SELECT
            gen_random_uuid(),
            rcase.contract_id,
            COALESCE(
                (SELECT MAX(existing.round_no) FROM {SCHEMA}.review_cycles existing
                 WHERE existing.contract_id = rcase.contract_id),
                0
            ) + ROW_NUMBER() OVER (PARTITION BY rcase.contract_id ORDER BY rcase.created_at ASC),
            COALESCE(rcase.resubmit_count, 0) + 1,
            'RENEWAL'::{SCHEMA}.review_cycle_purpose,
            CASE rcase.status
                WHEN 'IN_REVIEW' THEN 'IN_REVIEW'
                WHEN 'DECIDED'   THEN 'APPROVED'
                WHEN 'CANCELLED' THEN 'REJECTED'
                ELSE 'OPEN'
            END::{SCHEMA}.review_cycle_status,
            (SELECT id FROM {SCHEMA}.contract_versions
             WHERE contract_id = rcase.contract_id
             ORDER BY version_no DESC LIMIT 1),
            (SELECT id FROM {SCHEMA}.contract_versions
             WHERE contract_id = rcase.contract_id
               AND version_status = 'APPROVED'
             ORDER BY version_no DESC LIMIT 1),
            rcase.started_by,
            rcase.started_by,
            rcase.started_at,
            rcase.decided_at,
            rcase.proposed_value,
            rcase.proposed_currency,
            rcase.proposed_expiry_date,
            rcase.proposed_notice_period_days,
            rcase.reason,
            rcase.decision,
            rcase.decision_reason,
            rcase.decided_by,
            rcase.decided_at,
            rcase.new_expiry_date,
            rcase.new_notice_period_days,
            rcase.notice_sent_at,
            rcase.notice_method,
            rcase.notice_reference,
            rcase.notice_on_time,
            rcase.version,
            rcase.created_at,
            rcase.updated_at
        FROM {SCHEMA}.renewal_cases rcase
        """
    )

    op.execute(
        f"""
        INSERT INTO {SCHEMA}.review_steps (
            id, cycle_id, role, sequence, status,
            reviewer_user_id, due_date, decided_at, decision, decision_reason,
            created_at, updated_at
        )
        SELECT
            gen_random_uuid(),
            rc.id,
            rr.reviewer_role,
            ROW_NUMBER() OVER (PARTITION BY rc.id ORDER BY rr.sequence ASC),
            CASE rr.status
                WHEN 'DONE'      THEN 'APPROVED'
                WHEN 'RETURNED'  THEN 'RETURNED'
                WHEN 'IN_REVIEW' THEN 'IN_REVIEW'
                ELSE 'PENDING'
            END::{SCHEMA}.review_step_status,
            rr.reviewer_user_id,
            rr.due_date,
            rr.decided_at,
            CASE rr.status WHEN 'DONE' THEN 'APPROVE'::{SCHEMA}.review_step_decision ELSE NULL END,
            rr.decision_reason,
            now(),
            now()
        FROM {SCHEMA}.renewal_reviews rr
        JOIN {SCHEMA}.renewal_cases rcase ON rcase.id = rr.renewal_case_id
        JOIN {SCHEMA}.review_cycles rc
            ON rc.contract_id = rcase.contract_id
           AND rc.purpose = 'RENEWAL'::{SCHEMA}.review_cycle_purpose
           AND rc.created_at = rcase.created_at
        """
    )

    # Ensure every IN_REVIEW cycle has exactly its first incomplete step set to IN_REVIEW
    op.execute(
        f"""
        UPDATE {SCHEMA}.review_steps s
        SET status = 'IN_REVIEW'::{SCHEMA}.review_step_status
        FROM {SCHEMA}.review_cycles rc
        WHERE s.cycle_id = rc.id
          AND rc.status = 'IN_REVIEW'::{SCHEMA}.review_cycle_status
          AND s.status = 'PENDING'::{SCHEMA}.review_step_status
          AND NOT EXISTS (
              SELECT 1 FROM {SCHEMA}.review_steps s2
              WHERE s2.cycle_id = rc.id
                AND s2.status = 'IN_REVIEW'::{SCHEMA}.review_step_status
          )
          AND s.sequence = (
              SELECT MIN(s3.sequence) FROM {SCHEMA}.review_steps s3
              WHERE s3.cycle_id = rc.id
                AND s3.status = 'PENDING'::{SCHEMA}.review_step_status
          )
        """
    )

    # ------------------------------------------------------------------
    # 10. Drop legacy tables
    # ------------------------------------------------------------------
    op.drop_table("renewal_reviews", schema=SCHEMA)
    op.drop_table("renewal_cases", schema=SCHEMA)
    op.drop_table("contract_approvals", schema=SCHEMA)


def downgrade() -> None:
    op.create_table(
        "contract_approvals",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "contract_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.contracts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "approver_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "approver_role",
            sa.Enum(
                "PROCUREMENT",
                "LEGAL",
                "FINANCE",
                "SECURITY",
                name="approver_role",
                schema=SCHEMA,
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "PENDING",
                "IN_REVIEW",
                "DONE",
                "RETURNED",
                name="approval_status",
                schema=SCHEMA,
                create_type=False,
            ),
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint(
            "contract_id", "approver_user_id", name="uq_contract_approvals_contract_user"
        ),
        sa.CheckConstraint("sequence >= 1", name="contract_approval_sequence_positive"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_contract_approvals_user_status",
        "contract_approvals",
        ["approver_user_id", "status"],
        schema=SCHEMA,
    )
    op.execute(
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE {SCHEMA}.contract_approvals TO northstar_app"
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
            sa.ForeignKey(f"{SCHEMA}.contracts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(20), nullable=False, server_default="OPEN"),
        sa.Column(
            "started_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("recommendation", sa.String(20), nullable=True),
        sa.Column("recommendation_reason", sa.Text(), nullable=True),
        sa.Column(
            "recommended_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("recommended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision", sa.String(20), nullable=True),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column(
            "decided_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("new_expiry_date", sa.Date(), nullable=True),
        sa.Column("new_notice_period_days", sa.Integer(), nullable=True),
        sa.Column("notice_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notice_method", sa.String(20), nullable=True),
        sa.Column("notice_reference", sa.String(200), nullable=True),
        sa.Column("notice_on_time", sa.Boolean(), nullable=True),
        sa.Column("resubmit_note", sa.Text(), nullable=True),
        sa.Column("proposed_value", sa.Numeric(14, 2), nullable=True),
        sa.Column("proposed_currency", sa.String(3), nullable=True),
        sa.Column("proposed_expiry_date", sa.Date(), nullable=True),
        sa.Column("proposed_notice_period_days", sa.Integer(), nullable=True),
        sa.Column("returned_at_version_no", sa.Integer(), nullable=True),
        sa.Column("resubmit_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "last_return_reasons",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "uq_renewal_cases_one_open_per_contract",
        "renewal_cases",
        ["contract_id"],
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("status IN ('OPEN', 'IN_REVIEW')"),
    )
    op.create_index(
        "ix_renewal_cases_contract_id", "renewal_cases", ["contract_id"], schema=SCHEMA
    )
    op.execute(
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE {SCHEMA}.renewal_cases TO northstar_app"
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
            sa.ForeignKey(f"{SCHEMA}.renewal_cases.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "reviewer_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "reviewer_role",
            sa.Enum(
                "PROCUREMENT",
                "LEGAL",
                "FINANCE",
                "SECURITY",
                name="approver_role",
                schema=SCHEMA,
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "PENDING",
                "IN_REVIEW",
                "DONE",
                "RETURNED",
                name="approval_status",
                schema=SCHEMA,
                create_type=False,
            ),
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column(
            "contract_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.contract_versions.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.UniqueConstraint(
            "renewal_case_id",
            "reviewer_user_id",
            name="uq_renewal_reviews_case_reviewer",
        ),
        schema=SCHEMA,
    )
    op.execute(
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE {SCHEMA}.renewal_reviews TO northstar_app"
    )

    op.drop_table("review_round_events", schema=SCHEMA)
    op.drop_table("review_steps", schema=SCHEMA)
    op.drop_table("review_cycles", schema=SCHEMA)

    for enum_name in (
        "review_decision_category",
        "review_step_decision",
        "review_step_status",
        "review_cycle_status",
        "review_cycle_purpose",
    ):
        op.execute(f"DROP TYPE IF EXISTS {SCHEMA}.{enum_name}")

    op.drop_column("contracts", "auto_renewal", schema=SCHEMA)
    op.drop_column("contracts", "uplift", schema=SCHEMA)

    _OLD_EVENT_TYPES = (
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
    )
    _old_check = "event_type IN ('" + "', '".join(_OLD_EVENT_TYPES) + "')"
    for table in ("notifications", "email_log"):
        cname = (
            f"ck_{table}_notification_event_type"
            if table == "notifications"
            else f"ck_{table}_email_log_event_type"
        )
        op.execute(
            f"ALTER TABLE {SCHEMA}.{table} DROP CONSTRAINT IF EXISTS {cname}"
        )
        op.execute(
            f"ALTER TABLE {SCHEMA}.{table} "
            f"ADD CONSTRAINT {cname} CHECK ({_old_check})"
        )

"""Add effective_date, signed version flag, and workflow audit actions.

Revision ID: 0005_workflow_and_status_guards
Revises: 0004_audit_permission_denied
Create Date: 2026-11-28
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005_workflow_and_status_guards"
down_revision: str | Sequence[str] | None = "0004_audit_permission_denied"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE northstar.audit_action ADD VALUE IF NOT EXISTS 'APPROVAL_DECIDED'")
        op.execute("ALTER TYPE northstar.audit_action ADD VALUE IF NOT EXISTS 'VERSION_APPROVED'")
        op.execute("ALTER TYPE northstar.audit_action ADD VALUE IF NOT EXISTS 'SIGNED_COPY_UPLOADED'")

    op.add_column(
        "contracts",
        sa.Column("effective_date", sa.Date(), nullable=True),
        schema="northstar",
    )
    op.create_check_constraint(
        "contract_effective_before_expiry",
        "contracts",
        "effective_date IS NULL OR effective_date < expiry_date",
        schema="northstar",
    )

    op.add_column(
        "contract_versions",
        sa.Column(
            "is_signed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        schema="northstar",
    )

    # Backfill existing SIGNED/ACTIVE contracts so existing seed/data remain consistent
    op.execute(
        "UPDATE northstar.contracts "
        "SET effective_date = start_date "
        "WHERE status IN ('SIGNED', 'ACTIVE') AND effective_date IS NULL"
    )
    op.execute(
        "UPDATE northstar.contract_versions cv "
        "SET is_signed = true "
        "FROM northstar.contracts c "
        "WHERE cv.contract_id = c.id "
        "AND c.status IN ('SIGNED', 'ACTIVE') "
        "AND cv.version_status = 'APPROVED'"
    )


def downgrade() -> None:
    op.drop_column("contract_versions", "is_signed", schema="northstar")
    op.drop_constraint(
        "contract_effective_before_expiry",
        "contracts",
        schema="northstar",
        type_="check",
    )
    op.drop_column("contracts", "effective_date", schema="northstar")

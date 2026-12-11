"""CC-07 – Supplier lifecycle statuses, risk rating, and export audit action.

Revision ID: 0014_supplier_lifecycle_and_risk
Revises: 0013_unified_review_cycles
Create Date: 2026-12-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0014_supplier_lifecycle_and_risk"
down_revision: str | Sequence[str] | None = "0013_unified_review_cycles"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "northstar"


def upgrade() -> None:
    with op.get_context().autocommit_block():
        for val in ("ONBOARDING", "BLOCKED"):
            op.execute(f"ALTER TYPE {SCHEMA}.supplier_status ADD VALUE IF NOT EXISTS '{val}'")
        for action in (
            "SUPPLIER_STATUS_CHANGED",
            "SUPPLIER_RISK_UPDATED",
            "CONTRACTS_EXPORTED",
        ):
            op.execute(f"ALTER TYPE {SCHEMA}.audit_action ADD VALUE IF NOT EXISTS '{action}'")

    op.execute(f"CREATE TYPE {SCHEMA}.supplier_risk AS ENUM ('LOW', 'MEDIUM', 'HIGH')")

    op.add_column(
        "suppliers",
        sa.Column(
            "risk_rating",
            postgresql.ENUM(
                "LOW", "MEDIUM", "HIGH", name="supplier_risk", schema=SCHEMA, create_type=False
            ),
            nullable=True,
        ),
        schema=SCHEMA,
    )
    op.add_column(
        "suppliers",
        sa.Column("risk_note", sa.String(300), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "suppliers",
        sa.Column("status_reason", sa.String(300), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "suppliers",
        sa.Column("status_changed_at", sa.DateTime(timezone=True), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "suppliers",
        sa.Column(
            "status_changed_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.execute(
        f"UPDATE {SCHEMA}.suppliers SET status = 'INACTIVE' "
        "WHERE status IN ('ONBOARDING', 'BLOCKED')"
    )

    op.drop_column("suppliers", "status_changed_by", schema=SCHEMA)
    op.drop_column("suppliers", "status_changed_at", schema=SCHEMA)
    op.drop_column("suppliers", "status_reason", schema=SCHEMA)
    op.drop_column("suppliers", "risk_note", schema=SCHEMA)
    op.drop_column("suppliers", "risk_rating", schema=SCHEMA)

    op.execute(f"ALTER TABLE {SCHEMA}.suppliers ALTER COLUMN status DROP DEFAULT")
    op.execute(f"CREATE TYPE {SCHEMA}.supplier_status_old AS ENUM ('ACTIVE', 'INACTIVE')")
    op.execute(
        f"ALTER TABLE {SCHEMA}.suppliers ALTER COLUMN status "
        f"TYPE {SCHEMA}.supplier_status_old "
        f"USING status::text::{SCHEMA}.supplier_status_old"
    )
    op.execute(f"DROP TYPE {SCHEMA}.supplier_status")
    op.execute(f"ALTER TYPE {SCHEMA}.supplier_status_old RENAME TO supplier_status")
    op.execute(
        f"ALTER TABLE {SCHEMA}.suppliers ALTER COLUMN status "
        f"SET DEFAULT 'ACTIVE'::{SCHEMA}.supplier_status"
    )
    op.execute(f"DROP TYPE IF EXISTS {SCHEMA}.supplier_risk")

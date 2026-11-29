"""Add contracts.confidential and contracts.created_by_user_id.

Revision ID: 0008_contract_confidential
Revises: 0007_contract_category_source_ref
Create Date: 2026-11-29

confidential defaults to false so existing contracts keep current visibility.
created_by_user_id is nullable for pre-existing rows and set on API creation so
a Procurement user who creates a confidential contract retains access to it.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0008_contract_confidential"
down_revision: str | Sequence[str] | None = "0007_contract_category_source_ref"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "contracts",
        sa.Column(
            "confidential",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        schema="northstar",
    )
    op.add_column(
        "contracts",
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        schema="northstar",
    )
    op.create_foreign_key(
        "fk_contracts_created_by_user_id",
        "contracts",
        "users",
        ["created_by_user_id"],
        ["id"],
        source_schema="northstar",
        referent_schema="northstar",
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_contracts_created_by_user_id",
        "contracts",
        ["created_by_user_id"],
        schema="northstar",
    )


def downgrade() -> None:
    op.drop_index("ix_contracts_created_by_user_id", table_name="contracts", schema="northstar")
    op.drop_constraint(
        "fk_contracts_created_by_user_id", "contracts", schema="northstar", type_="foreignkey"
    )
    op.drop_column("contracts", "created_by_user_id", schema="northstar")
    op.drop_column("contracts", "confidential", schema="northstar")

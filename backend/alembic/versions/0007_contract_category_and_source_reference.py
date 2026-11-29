"""Add contract category (fixed list) and source_reference (https link).

Revision ID: 0007_contract_category_source_ref
Revises: 0006_locking_and_idempotency
Create Date: 2026-11-29

Both columns are nullable so existing rows stay valid. Category is required on
create at the API level (ContractCreate). Existing contracts are backfilled from
their supplier's free-text category; anything that does not map becomes OTHER.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0007_contract_category_source_ref"
down_revision: str | Sequence[str] | None = "0006_locking_and_idempotency"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CATEGORY_VALUES = (
    "IT_SERVICES",
    "SOFTWARE",
    "CLOUD_HOSTING",
    "FACILITIES",
    "CONSULTING",
    "LOGISTICS",
    "PRINTING",
    "EQUIPMENT",
    "OTHER",
)


def upgrade() -> None:
    values_sql = ", ".join(f"'{v}'" for v in CATEGORY_VALUES)
    op.execute(f"CREATE TYPE northstar.contract_category AS ENUM ({values_sql})")

    op.add_column(
        "contracts",
        sa.Column(
            "category",
            postgresql.ENUM(
                *CATEGORY_VALUES, name="contract_category", schema="northstar", create_type=False
            ),
            nullable=True,
        ),
        schema="northstar",
    )
    op.add_column(
        "contracts",
        sa.Column("source_reference", sa.String(length=500), nullable=True),
        schema="northstar",
    )
    op.create_check_constraint(
        "contract_source_reference_https",
        "contracts",
        "source_reference IS NULL OR source_reference ~ '^https://[^[:space:]]+$'",
        schema="northstar",
    )

    # Backfill existing contracts from the supplier's free-text category.
    op.execute(
        """
        UPDATE northstar.contracts AS c
        SET category = (
            CASE lower(trim(s.category))
                WHEN 'it services' THEN 'IT_SERVICES'
                WHEN 'software' THEN 'SOFTWARE'
                WHEN 'cloud hosting' THEN 'CLOUD_HOSTING'
                WHEN 'facilities' THEN 'FACILITIES'
                WHEN 'consulting' THEN 'CONSULTING'
                WHEN 'logistics' THEN 'LOGISTICS'
                WHEN 'printing' THEN 'PRINTING'
                WHEN 'equipment' THEN 'EQUIPMENT'
                ELSE 'OTHER'
            END
        )::northstar.contract_category
        FROM northstar.suppliers AS s
        WHERE c.supplier_id = s.id AND c.category IS NULL
        """
    )


def downgrade() -> None:
    op.drop_constraint(
        "contract_source_reference_https", "contracts", schema="northstar", type_="check"
    )
    op.drop_column("contracts", "source_reference", schema="northstar")
    op.drop_column("contracts", "category", schema="northstar")
    op.execute("DROP TYPE IF EXISTS northstar.contract_category")

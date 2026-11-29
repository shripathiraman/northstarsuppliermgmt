"""initial schema

Revision ID: 20261129_initial
Revises:
Create Date: 2026-11-29 10:04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261129_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "NorthStar"


def upgrade() -> None:
    op.execute(sa.text(f'CREATE SCHEMA IF NOT EXISTS "{SCHEMA}"'))

    op.execute(
        sa.text(
            f"""CREATE TYPE "{SCHEMA}".user_role AS ENUM (
        'PROCUREMENT','LEGAL','FINANCE','SECURITY','BUSINESS_OWNER','ADMIN'
        )"""
        )
    )
    op.execute(
        sa.text(
            f"""CREATE TYPE "{SCHEMA}".supplier_status AS ENUM (
        'ACTIVE','INACTIVE'
        )"""
        )
    )
    op.execute(
        sa.text(
            f"""CREATE TYPE "{SCHEMA}".contract_type AS ENUM (
        'SERVICES','LICENCE','SLA','SUPPLY','OTHER'
        )"""
        )
    )
    op.execute(
        sa.text(
            f"""CREATE TYPE "{SCHEMA}".contract_status AS ENUM (
        'DRAFT','IN_REVIEW','APPROVED','SIGNED','ACTIVE','TERMINATED'
        )"""
        )
    )

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column(
            "role",
            postgresql.ENUM(
                "PROCUREMENT",
                "LEGAL",
                "FINANCE",
                "SECURITY",
                "BUSINESS_OWNER",
                "ADMIN",
                name="user_role",
                schema=SCHEMA,
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("department", sa.String(length=80), nullable=True),
        sa.Column("password_hash", sa.String(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.PrimaryKeyConstraint("id", name=op.f("users_pkey")),
        sa.UniqueConstraint("email", name=op.f("users_email_key")),
        schema=SCHEMA,
    )
    op.create_table(
        "suppliers",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("supplier_code", sa.String(length=12), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("country", sa.String(length=2), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("erp_reference", sa.String(length=40), nullable=True),
        sa.Column("contact_name", sa.String(length=120), nullable=True),
        sa.Column("contact_email", sa.String(length=254), nullable=True),
        sa.Column(
            "status",
            postgresql.ENUM(
                "ACTIVE", "INACTIVE", name="supplier_status", schema=SCHEMA, create_type=False
            ),
            nullable=False,
            server_default=sa.text("'ACTIVE'"),
        ),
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
        sa.CheckConstraint("country ~ '^[A-Z]{2}$'", name=op.f("suppliers_country_check")),
        sa.PrimaryKeyConstraint("id", name=op.f("suppliers_pkey")),
        sa.UniqueConstraint("supplier_code", name=op.f("suppliers_supplier_code_key")),
        sa.UniqueConstraint("erp_reference", name=op.f("suppliers_erp_reference_key")),
        schema=SCHEMA,
    )
    op.create_index(
        "uq_suppliers_name_country_ci",
        "suppliers",
        [sa.text("lower(name)", quoted=False), "country"],
        unique=True,
        schema=SCHEMA,
    )

    op.create_table(
        "contracts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("contract_ref", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("supplier_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "contract_type",
            postgresql.ENUM(
                "SERVICES",
                "LICENCE",
                "SLA",
                "SUPPLY",
                "OTHER",
                name="contract_type",
                schema=SCHEMA,
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            postgresql.ENUM(
                "DRAFT",
                "IN_REVIEW",
                "APPROVED",
                "SIGNED",
                "ACTIVE",
                "TERMINATED",
                name="contract_status",
                schema=SCHEMA,
                create_type=False,
            ),
            nullable=False,
            server_default=sa.text("'DRAFT'"),
        ),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("expiry_date", sa.Date(), nullable=False),
        sa.Column("notice_period_days", sa.Integer(), nullable=False),
        sa.Column(
            "notice_deadline",
            sa.Date(),
            sa.Computed("expiry_date - notice_period_days", persisted=True),
            nullable=False,
        ),
        sa.Column("value", sa.Numeric(14, 2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=True),
        sa.Column("next_action_text", sa.String(length=300), nullable=True),
        sa.Column("next_action_owner_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("next_action_due", sa.Date(), nullable=True),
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
        sa.CheckConstraint("expiry_date > start_date", name=op.f("contracts_date_range_check")),
        sa.CheckConstraint("notice_period_days >= 0", name=op.f("contracts_notice_period_check")),
        sa.CheckConstraint("value IS NULL OR value >= 0", name=op.f("contracts_value_check")),
        sa.ForeignKeyConstraint(
            ["supplier_id"], [f"{SCHEMA}.suppliers.id"], name=op.f("contracts_supplier_id_fkey")
        ),
        sa.ForeignKeyConstraint(
            ["owner_user_id"], [f"{SCHEMA}.users.id"], name=op.f("contracts_owner_user_id_fkey")
        ),
        sa.ForeignKeyConstraint(
            ["next_action_owner_id"],
            [f"{SCHEMA}.users.id"],
            name=op.f("contracts_next_action_owner_id_fkey"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("contracts_pkey")),
        sa.UniqueConstraint("contract_ref", name=op.f("contracts_contract_ref_key")),
        schema=SCHEMA,
    )
    op.create_index(
        op.f("contracts_notice_deadline_idx"),
        "contracts",
        ["notice_deadline"],
        unique=False,
        schema=SCHEMA,
    )
    op.create_index(
        op.f("contracts_owner_user_id_idx"),
        "contracts",
        ["owner_user_id"],
        unique=False,
        schema=SCHEMA,
    )

    op.create_table(
        "contract_approvals",
        sa.Column("contract_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("approver_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["contract_id"],
            [f"{SCHEMA}.contracts.id"],
            name=op.f("contract_approvals_contract_id_fkey"),
        ),
        sa.ForeignKeyConstraint(
            ["approver_user_id"],
            [f"{SCHEMA}.users.id"],
            name=op.f("contract_approvals_approver_user_id_fkey"),
        ),
        sa.PrimaryKeyConstraint(
            "contract_id", "approver_user_id", name=op.f("contract_approvals_pkey")
        ),
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_table("contract_approvals", schema=SCHEMA)
    op.drop_index(op.f("contracts_owner_user_id_idx"), table_name="contracts", schema=SCHEMA)
    op.drop_index(op.f("contracts_notice_deadline_idx"), table_name="contracts", schema=SCHEMA)
    op.drop_table("contracts", schema=SCHEMA)
    op.drop_index("uq_suppliers_name_country_ci", table_name="suppliers", schema=SCHEMA)
    op.drop_table("suppliers", schema=SCHEMA)
    op.drop_table("users", schema=SCHEMA)

    op.execute(sa.text(f'DROP TYPE IF EXISTS "{SCHEMA}".contract_status'))
    op.execute(sa.text(f'DROP TYPE IF EXISTS "{SCHEMA}".contract_type'))
    op.execute(sa.text(f'DROP TYPE IF EXISTS "{SCHEMA}".supplier_status'))
    op.execute(sa.text(f'DROP TYPE IF EXISTS "{SCHEMA}".user_role'))

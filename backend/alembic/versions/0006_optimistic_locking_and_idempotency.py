"""Add optimistic locking version columns and idempotency_keys table.

Revision ID: 0006_optimistic_locking_and_idempotency
Revises: 0005_workflow_and_status_guards
Create Date: 2026-11-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0006_locking_and_idempotency"
down_revision: str | Sequence[str] | None = "0005_workflow_and_status_guards"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for table in ("contracts", "suppliers", "users"):
        op.add_column(
            table,
            sa.Column(
                "version",
                sa.Integer(),
                nullable=False,
                server_default=sa.text("1"),
            ),
            schema="northstar",
        )
        op.create_check_constraint(
            f"{table[:-1]}_version_positive",
            table,
            "version >= 1",
            schema="northstar",
        )

    op.create_table(
        "idempotency_keys",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("method", sa.String(length=10), nullable=False),
        sa.Column("path", sa.String(length=255), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("request_hash", sa.CHAR(length=64), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("response_body", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["northstar.users.id"],
            name="fk_idempotency_keys_actor_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_idempotency_keys"),
        sa.UniqueConstraint(
            "actor_user_id",
            "method",
            "path",
            "idempotency_key",
            name="uq_idempotency_keys_scope",
        ),
        schema="northstar",
    )
    op.create_index(
        "ix_idempotency_keys_expires_at",
        "idempotency_keys",
        ["expires_at"],
        unique=False,
        schema="northstar",
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON northstar.idempotency_keys TO northstar_app"
    )


def downgrade() -> None:
    op.execute("REVOKE ALL PRIVILEGES ON northstar.idempotency_keys FROM northstar_app")
    op.drop_index("ix_idempotency_keys_expires_at", table_name="idempotency_keys", schema="northstar")
    op.drop_table("idempotency_keys", schema="northstar")

    for table in ("users", "suppliers", "contracts"):
        op.drop_constraint(f"{table[:-1]}_version_positive", table, schema="northstar", type_="check")
        op.drop_column(table, "version", schema="northstar")

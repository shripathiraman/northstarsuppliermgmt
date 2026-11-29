"""add workspace approval, document version, and audit tables

Revision ID: 20261129_workspace
Revises: 20261129_initial
Create Date: 2026-11-29 10:28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261129_workspace"
down_revision: str | None = "20261129_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "NorthStar"


def upgrade() -> None:
    approval_status = postgresql.ENUM(
        "PENDING",
        "IN_REVIEW",
        "DONE",
        "RETURNED",
        name="approval_status",
        schema=SCHEMA,
    )
    version_status = postgresql.ENUM(
        "DRAFT",
        "APPROVED",
        "SUPERSEDED",
        name="version_status",
        schema=SCHEMA,
    )
    audit_action = postgresql.ENUM(
        "SUPPLIER_CREATED",
        "SUPPLIER_UPDATED",
        "CONTRACT_CREATED",
        "CONTRACT_UPDATED",
        "VERSION_UPLOADED",
        "APPROVERS_ASSIGNED",
        "DOCUMENT_VIEWED",
        "LOGIN",
        name="audit_action",
        schema=SCHEMA,
    )
    approval_status.create(op.get_bind(), checkfirst=True)
    version_status.create(op.get_bind(), checkfirst=True)
    audit_action.create(op.get_bind(), checkfirst=True)

    op.add_column(
        "contract_approvals",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        schema=SCHEMA,
    )
    op.add_column(
        "contract_approvals",
        sa.Column("approver_role", sa.String(length=30), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "contract_approvals",
        sa.Column("sequence", sa.Integer(), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "contract_approvals",
        sa.Column(
            "status",
            postgresql.ENUM(
                name="approval_status",
                schema=SCHEMA,
                create_type=False,
            ),
            server_default=sa.text("'PENDING'"),
            nullable=False,
        ),
        schema=SCHEMA,
    )
    op.add_column(
        "contract_approvals",
        sa.Column("due_date", sa.Date(), nullable=True),
        schema=SCHEMA,
    )
    op.execute(
        sa.text(
            f"""
            UPDATE "{SCHEMA}".contract_approvals AS approval
            SET approver_role = users.role,
                sequence = ranked.sequence
            FROM "{SCHEMA}".users AS users,
                 (
                     SELECT contract_id, approver_user_id,
                            row_number() OVER (
                                PARTITION BY contract_id
                                ORDER BY approver_user_id
                            ) AS sequence
                     FROM "{SCHEMA}".contract_approvals
                 ) AS ranked
            WHERE approval.approver_user_id = users.id
              AND approval.contract_id = ranked.contract_id
              AND approval.approver_user_id = ranked.approver_user_id
            """
        )
    )
    op.alter_column(
        "contract_approvals",
        "approver_role",
        existing_type=sa.String(length=30),
        nullable=False,
        schema=SCHEMA,
    )
    op.alter_column(
        "contract_approvals",
        "sequence",
        existing_type=sa.Integer(),
        nullable=False,
        schema=SCHEMA,
    )
    op.drop_constraint(
        "contract_approvals_pkey",
        "contract_approvals",
        schema=SCHEMA,
        type_="primary",
    )
    op.create_primary_key(
        "contract_approvals_pkey",
        "contract_approvals",
        ["id"],
        schema=SCHEMA,
    )
    op.create_unique_constraint(
        "uq_contract_approvals_contract_user",
        "contract_approvals",
        ["contract_id", "approver_user_id"],
        schema=SCHEMA,
    )
    op.create_check_constraint(
        "ck_contract_approvals_sequence",
        "contract_approvals",
        "sequence > 0",
        schema=SCHEMA,
    )
    op.create_index(
        "ix_contract_approvals_user_status",
        "contract_approvals",
        ["approver_user_id", "status"],
        schema=SCHEMA,
    )

    op.create_table(
        "contract_versions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("contract_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column(
            "version_status",
            postgresql.ENUM(
                name="version_status",
                schema=SCHEMA,
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=127), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("storage_key", sa.String(), nullable=False),
        sa.Column("uploaded_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "uploaded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("version_no > 0", name="ck_contract_versions_version_no"),
        sa.CheckConstraint(
            "size_bytes BETWEEN 1 AND 20971520",
            name="ck_contract_versions_size_bytes",
        ),
        sa.CheckConstraint(
            "sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_contract_versions_sha256",
        ),
        sa.ForeignKeyConstraint(
            ["contract_id"],
            [f"{SCHEMA}.contracts.id"],
            name="fk_contract_versions_contract_id",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"],
            [f"{SCHEMA}.users.id"],
            name="fk_contract_versions_uploaded_by",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_contract_versions"),
        sa.UniqueConstraint("storage_key", name="uq_contract_versions_storage_key"),
        sa.UniqueConstraint(
            "contract_id",
            "version_no",
            name="uq_contract_versions_contract_version",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "uq_contract_versions_approved_per_contract",
        "contract_versions",
        ["contract_id"],
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("version_status = 'APPROVED'"),
    )

    op.create_table(
        "audit_events",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("entity_type", sa.String(), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("contract_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "action",
            postgresql.ENUM(
                name="audit_action",
                schema=SCHEMA,
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["contract_id"],
            [f"{SCHEMA}.contracts.id"],
            name="fk_audit_events_contract_id",
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            [f"{SCHEMA}.users.id"],
            name="fk_audit_events_actor_user_id",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_audit_events"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_audit_events_contract_occurred_at",
        "audit_events",
        ["contract_id", "occurred_at"],
        schema=SCHEMA,
        postgresql_ops={"occurred_at": "DESC"},
    )


def downgrade() -> None:
    op.drop_index(
        "ix_audit_events_contract_occurred_at",
        table_name="audit_events",
        schema=SCHEMA,
    )
    op.drop_table("audit_events", schema=SCHEMA)
    op.drop_index(
        "uq_contract_versions_approved_per_contract",
        table_name="contract_versions",
        schema=SCHEMA,
    )
    op.drop_table("contract_versions", schema=SCHEMA)

    op.drop_index(
        "ix_contract_approvals_user_status",
        table_name="contract_approvals",
        schema=SCHEMA,
    )
    op.drop_constraint(
        "uq_contract_approvals_contract_user",
        "contract_approvals",
        schema=SCHEMA,
        type_="unique",
    )
    op.drop_constraint(
        "ck_contract_approvals_sequence",
        "contract_approvals",
        schema=SCHEMA,
        type_="check",
    )
    op.drop_constraint(
        "contract_approvals_pkey",
        "contract_approvals",
        schema=SCHEMA,
        type_="primary",
    )
    op.drop_column("contract_approvals", "due_date", schema=SCHEMA)
    op.drop_column("contract_approvals", "status", schema=SCHEMA)
    op.drop_column("contract_approvals", "sequence", schema=SCHEMA)
    op.drop_column("contract_approvals", "approver_role", schema=SCHEMA)
    op.drop_column("contract_approvals", "id", schema=SCHEMA)
    op.create_primary_key(
        "contract_approvals_pkey",
        "contract_approvals",
        ["contract_id", "approver_user_id"],
        schema=SCHEMA,
    )

    op.execute(sa.text(f'DROP TYPE "{SCHEMA}".audit_action'))
    op.execute(sa.text(f'DROP TYPE "{SCHEMA}".version_status'))
    op.execute(sa.text(f'DROP TYPE "{SCHEMA}".approval_status'))

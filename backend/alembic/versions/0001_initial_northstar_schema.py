"""Initial northstar schema, tables, sequences, indexes, trigger, and role grants.

Revision ID: 0001_initial_northstar
Revises:
Create Date: 2026-11-28
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from app.core.config import get_core_settings

revision: str = "0001_initial_northstar"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _pg_enum(name: str, *values: str) -> postgresql.ENUM:
    return postgresql.ENUM(*values, name=name, schema="northstar", create_type=False)


def upgrade() -> None:
    settings = get_core_settings()
    app_pwd = settings.northstar_app_password.replace("'", "''")

    op.execute("CREATE SCHEMA IF NOT EXISTS northstar")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm SCHEMA northstar")

    # Enum types in northstar schema
    op.execute(
        "CREATE TYPE northstar.user_role AS ENUM "
        "('PROCUREMENT', 'LEGAL', 'FINANCE', 'SECURITY', 'BUSINESS_OWNER', 'ADMIN')"
    )
    op.execute(
        "CREATE TYPE northstar.approver_role AS ENUM "
        "('PROCUREMENT', 'LEGAL', 'FINANCE', 'SECURITY')"
    )
    op.execute("CREATE TYPE northstar.supplier_status AS ENUM ('ACTIVE', 'INACTIVE')")
    op.execute(
        "CREATE TYPE northstar.contract_type AS ENUM "
        "('SERVICES', 'LICENCE', 'SLA', 'SUPPLY', 'OTHER')"
    )
    op.execute(
        "CREATE TYPE northstar.contract_status AS ENUM "
        "('DRAFT', 'IN_REVIEW', 'APPROVED', 'SIGNED', 'ACTIVE', 'TERMINATED')"
    )
    op.execute("CREATE TYPE northstar.version_status AS ENUM ('DRAFT', 'APPROVED', 'SUPERSEDED')")
    op.execute(
        "CREATE TYPE northstar.approval_status AS ENUM "
        "('PENDING', 'IN_REVIEW', 'DONE', 'RETURNED')"
    )
    op.execute(
        "CREATE TYPE northstar.audit_action AS ENUM ("
        "'SUPPLIER_CREATED', 'SUPPLIER_UPDATED', 'CONTRACT_CREATED', 'CONTRACT_UPDATED', "
        "'VERSION_UPLOADED', 'APPROVERS_ASSIGNED', 'DOCUMENT_VIEWED', 'LOGIN'"
        ")"
    )

    # Reference sequences
    op.execute("CREATE SEQUENCE northstar.supplier_code_seq START WITH 1 INCREMENT BY 1")
    op.execute("CREATE SEQUENCE northstar.contract_ref_seq START WITH 1 INCREMENT BY 1")

    # Tables
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column(
            "role",
            _pg_enum("user_role", "PROCUREMENT", "LEGAL", "FINANCE", "SECURITY", "BUSINESS_OWNER", "ADMIN"),
            nullable=False,
        ),
        sa.Column("department", sa.String(length=80), nullable=True),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("email", name="uq_users_email"),
        schema="northstar",
    )

    op.create_table(
        "suppliers",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("supplier_code", sa.String(length=12), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("country", sa.CHAR(length=2), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("erp_reference", sa.String(length=40), nullable=True),
        sa.Column("contact_name", sa.String(length=120), nullable=True),
        sa.Column("contact_email", sa.String(length=254), nullable=True),
        sa.Column(
            "status",
            _pg_enum("supplier_status", "ACTIVE", "INACTIVE"),
            server_default=sa.text("'ACTIVE'"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("country ~ '^[A-Z]{2}$'", name="ck_suppliers_supplier_country_iso2"),
        sa.PrimaryKeyConstraint("id", name="pk_suppliers"),
        sa.UniqueConstraint("supplier_code", name="uq_suppliers_supplier_code"),
        sa.UniqueConstraint("erp_reference", name="uq_suppliers_erp_reference"),
        schema="northstar",
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_suppliers_lower_name_country "
        "ON northstar.suppliers (lower(name), country)"
    )
    op.execute(
        "CREATE INDEX ix_suppliers_name_trgm "
        "ON northstar.suppliers USING gin (name northstar.gin_trgm_ops)"
    )

    op.create_table(
        "contracts",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("contract_ref", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("supplier_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "contract_type",
            _pg_enum("contract_type", "SERVICES", "LICENCE", "SLA", "SUPPLY", "OTHER"),
            nullable=False,
        ),
        sa.Column(
            "status",
            _pg_enum("contract_status", "DRAFT", "IN_REVIEW", "APPROVED", "SIGNED", "ACTIVE", "TERMINATED"),
            server_default=sa.text("'DRAFT'"),
            nullable=False,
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
        sa.Column("value", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("currency", sa.CHAR(length=3), nullable=True),
        sa.Column("next_action_text", sa.String(length=300), nullable=True),
        sa.Column("next_action_owner_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("next_action_due", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("expiry_date > start_date", name="ck_contracts_contract_expiry_after_start"),
        sa.CheckConstraint("notice_period_days >= 0", name="ck_contracts_contract_notice_period_non_negative"),
        sa.CheckConstraint("value IS NULL OR value >= 0", name="ck_contracts_contract_value_non_negative"),
        sa.CheckConstraint("currency IS NULL OR currency ~ '^[A-Z]{3}$'", name="ck_contracts_contract_currency_iso4217"),
        sa.ForeignKeyConstraint(["supplier_id"], ["northstar.suppliers.id"], name="fk_contracts_supplier_id_suppliers", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["owner_user_id"], ["northstar.users.id"], name="fk_contracts_owner_user_id_users", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["next_action_owner_id"], ["northstar.users.id"], name="fk_contracts_next_action_owner_id_users", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_contracts"),
        sa.UniqueConstraint("contract_ref", name="uq_contracts_contract_ref"),
        schema="northstar",
    )
    op.create_index("ix_contracts_notice_deadline", "contracts", ["notice_deadline"], schema="northstar")
    op.create_index("ix_contracts_owner_user_id", "contracts", ["owner_user_id"], schema="northstar")
    op.execute(
        "CREATE INDEX ix_contracts_title_trgm "
        "ON northstar.contracts USING gin (title northstar.gin_trgm_ops)"
    )

    op.create_table(
        "contract_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("contract_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column(
            "version_status",
            _pg_enum("version_status", "DRAFT", "APPROVED", "SUPERSEDED"),
            nullable=False,
        ),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=120), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.CHAR(length=64), nullable=False),
        sa.Column("storage_key", sa.String(length=512), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("uploaded_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("version_no >= 1", name="ck_contract_versions_contract_version_no_positive"),
        sa.CheckConstraint("size_bytes > 0 AND size_bytes <= 20971520", name="ck_contract_versions_contract_version_size_range"),
        sa.ForeignKeyConstraint(["contract_id"], ["northstar.contracts.id"], name="fk_contract_versions_contract_id_contracts", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["uploaded_by"], ["northstar.users.id"], name="fk_contract_versions_uploaded_by_users", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_contract_versions"),
        sa.UniqueConstraint("contract_id", "version_no", name="uq_contract_versions_contract_version_no"),
        schema="northstar",
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_contract_versions_one_approved "
        "ON northstar.contract_versions (contract_id) "
        "WHERE version_status = 'APPROVED'"
    )

    op.create_table(
        "contract_approvals",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("contract_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("approver_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "approver_role",
            _pg_enum("approver_role", "PROCUREMENT", "LEGAL", "FINANCE", "SECURITY"),
            nullable=False,
        ),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            _pg_enum("approval_status", "PENDING", "IN_REVIEW", "DONE", "RETURNED"),
            server_default=sa.text("'PENDING'"),
            nullable=False,
        ),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("sequence >= 1", name="ck_contract_approvals_contract_approval_sequence_positive"),
        sa.ForeignKeyConstraint(["contract_id"], ["northstar.contracts.id"], name="fk_contract_approvals_contract_id_contracts", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["approver_user_id"], ["northstar.users.id"], name="fk_contract_approvals_approver_user_id_users", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_contract_approvals"),
        sa.UniqueConstraint("contract_id", "approver_user_id", name="uq_contract_approvals_contract_user"),
        schema="northstar",
    )
    op.create_index(
        "ix_contract_approvals_user_status",
        "contract_approvals",
        ["approver_user_id", "status"],
        schema="northstar",
    )

    op.create_table(
        "audit_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("entity_type", sa.String(length=40), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("contract_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "action",
            _pg_enum(
                "audit_action",
                "SUPPLIER_CREATED",
                "SUPPLIER_UPDATED",
                "CONTRACT_CREATED",
                "CONTRACT_UPDATED",
                "VERSION_UPLOADED",
                "APPROVERS_ASSIGNED",
                "DOCUMENT_VIEWED",
                "LOGIN",
            ),
            nullable=False,
        ),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.ForeignKeyConstraint(["contract_id"], ["northstar.contracts.id"], name="fk_audit_events_contract_id_contracts", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["northstar.users.id"], name="fk_audit_events_actor_user_id_users", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_audit_events"),
        schema="northstar",
    )
    op.execute(
        "CREATE INDEX ix_audit_events_contract_occurred "
        "ON northstar.audit_events (contract_id, occurred_at DESC)"
    )

    # Append-only trigger on audit_events
    op.execute(
        """
        CREATE OR REPLACE FUNCTION northstar.prevent_audit_modification()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'northstar.audit_events is append-only: % is not allowed', TG_OP;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_audit_events_append_only
        BEFORE UPDATE OR DELETE ON northstar.audit_events
        FOR EACH ROW EXECUTE FUNCTION northstar.prevent_audit_modification();
        """
    )

    # Least-privilege application role northstar_app
    op.execute(
        f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'northstar_app') THEN
                CREATE ROLE northstar_app LOGIN PASSWORD '{app_pwd}';
            ELSE
                ALTER ROLE northstar_app WITH LOGIN PASSWORD '{app_pwd}';
            END IF;
        END
        $$;
        """
    )
    op.execute("GRANT USAGE ON SCHEMA northstar TO northstar_app")
    op.execute("GRANT USAGE, SELECT ON SEQUENCE northstar.supplier_code_seq, northstar.contract_ref_seq TO northstar_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON northstar.users, northstar.suppliers, northstar.contracts, northstar.contract_versions TO northstar_app")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON northstar.contract_approvals TO northstar_app")
    op.execute("GRANT SELECT, INSERT ON northstar.audit_events TO northstar_app")


def downgrade() -> None:
    op.execute("REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA northstar FROM northstar_app")
    op.execute("REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA northstar FROM northstar_app")
    op.execute("REVOKE USAGE ON SCHEMA northstar FROM northstar_app")

    op.execute("DROP TRIGGER IF EXISTS trg_audit_events_append_only ON northstar.audit_events")
    op.execute("DROP FUNCTION IF EXISTS northstar.prevent_audit_modification()")

    op.drop_table("audit_events", schema="northstar")
    op.drop_table("contract_approvals", schema="northstar")
    op.drop_table("contract_versions", schema="northstar")
    op.drop_table("contracts", schema="northstar")
    op.drop_table("suppliers", schema="northstar")
    op.drop_table("users", schema="northstar")

    op.execute("DROP SEQUENCE IF EXISTS northstar.contract_ref_seq")
    op.execute("DROP SEQUENCE IF EXISTS northstar.supplier_code_seq")

    op.execute("DROP TYPE IF EXISTS northstar.audit_action")
    op.execute("DROP TYPE IF EXISTS northstar.approval_status")
    op.execute("DROP TYPE IF EXISTS northstar.version_status")
    op.execute("DROP TYPE IF EXISTS northstar.contract_status")
    op.execute("DROP TYPE IF EXISTS northstar.contract_type")
    op.execute("DROP TYPE IF EXISTS northstar.supplier_status")
    op.execute("DROP TYPE IF EXISTS northstar.approver_role")
    op.execute("DROP TYPE IF EXISTS northstar.user_role")

    op.execute("DROP EXTENSION IF EXISTS pg_trgm")

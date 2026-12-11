"""CC-08 - Generic documents, versions, files, extracted texts, and compliance notifications.

Revision ID: 0015_documents_and_text_extraction
Revises: 0014_supplier_lifecycle_and_risk
Create Date: 2026-12-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0015_documents_and_text_extraction"
down_revision: str | Sequence[str] | None = "0014_supplier_lifecycle_and_risk"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "northstar"

_PREV_NOTIFICATION_EVENT_TYPES = (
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
    "REVIEW_CYCLE_SUBMITTED",
    "REVIEW_DUE_SOON",
    "REVIEW_STEP_DECIDED",
    "REVIEW_STEP_DELEGATED",
    "REVIEW_ESCALATED",
)

_NEW_NOTIFICATION_EVENT_TYPES = (
    *_PREV_NOTIFICATION_EVENT_TYPES,
    "COMPLIANCE_EXPIRING",
    "COMPLIANCE_EXPIRED",
)

_CONTRACT_DOC_TYPES = (
    "SOW",
    "NDA",
    "ANNEX",
    "AMENDMENT_LETTER",
    "CORRESPONDENCE",
    "OTHER_CONTRACT",
)
_SUPPLIER_DOC_TYPES = (
    "ISO_CERTIFICATE",
    "INSURANCE_CERTIFICATE",
    "DATA_PROCESSING_AGREEMENT",
    "FINANCIAL_STATEMENT",
    "COMPANY_REGISTRATION",
    "OTHER_SUPPLIER",
)
_LIBRARY_DOC_TYPES = (
    "POLICY",
    "CLAUSE_TEMPLATE",
    "CONTRACT_TEMPLATE",
    "DELEGATION_MATRIX",
)
_ALL_DOC_TYPES = _CONTRACT_DOC_TYPES + _SUPPLIER_DOC_TYPES + _LIBRARY_DOC_TYPES


def _sql_in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


def _update_notification_checks(event_types: tuple[str, ...]) -> None:
    check_expr = "event_type IN (" + _sql_in(event_types) + ")"
    for table in ("notifications", "email_log"):
        for drop_name in (
            f"ck_{table}_notification_event_type",
            f"ck_{table}_email_log_event_type",
            f"ck_{table}_ck_{table}_notification_event_type",
            f"ck_{table}_ck_{table}_email_log_event_type",
        ):
            op.execute(f"ALTER TABLE {SCHEMA}.{table} DROP CONSTRAINT IF EXISTS {drop_name}")
        cname = (
            f"ck_{table}_notification_event_type"
            if table == "notifications"
            else f"ck_{table}_email_log_event_type"
        )
        op.execute(f"ALTER TABLE {SCHEMA}.{table} ADD CONSTRAINT {cname} CHECK ({check_expr})")


def upgrade() -> None:
    with op.get_context().autocommit_block():
        for action in (
            "DOCUMENT_CREATED",
            "DOCUMENT_VERSION_UPLOADED",
            "DOCUMENT_UPDATED",
            "DOCUMENT_ARCHIVED",
            "DOCUMENT_SEARCHED",
            "TEXT_EXTRACTED",
        ):
            op.execute(f"ALTER TYPE {SCHEMA}.audit_action ADD VALUE IF NOT EXISTS '{action}'")

    op.execute(
        f"CREATE TYPE {SCHEMA}.document_owner_type AS ENUM ('CONTRACT', 'SUPPLIER', 'LIBRARY')"
    )
    op.execute(
        f"CREATE TYPE {SCHEMA}.document_type AS ENUM ({_sql_in(_ALL_DOC_TYPES)})"
    )
    op.execute(f"CREATE TYPE {SCHEMA}.document_status AS ENUM ('ACTIVE', 'ARCHIVED')")
    op.execute(
        f"CREATE TYPE {SCHEMA}.extraction_status AS ENUM ('PENDING', 'EXTRACTED', 'NO_TEXT', 'FAILED')"
    )
    op.execute(
        f"CREATE TYPE {SCHEMA}.document_source_kind AS ENUM ('CONTRACT_VERSION', 'DOCUMENT_VERSION')"
    )

    op.create_table(
        "documents",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "owner_type",
            postgresql.ENUM(
                "CONTRACT",
                "SUPPLIER",
                "LIBRARY",
                name="document_owner_type",
                schema=SCHEMA,
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "contract_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.contracts.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "supplier_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.suppliers.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "doc_type",
            postgresql.ENUM(
                *_ALL_DOC_TYPES,
                name="document_type",
                schema=SCHEMA,
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.String(500), nullable=True),
        sa.Column("expiry_date", sa.Date, nullable=True),
        sa.Column(
            "status",
            postgresql.ENUM(
                "ACTIVE",
                "ARCHIVED",
                name="document_status",
                schema=SCHEMA,
                create_type=False,
            ),
            nullable=False,
            server_default=sa.text("'ACTIVE'"),
        ),
        sa.Column("archived_reason", sa.String(300), nullable=True),
        sa.Column("current_version_no", sa.Integer, nullable=False, server_default=sa.text("1")),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("version", sa.Integer, nullable=False, server_default=sa.text("1")),
        sa.CheckConstraint(
            "(owner_type = 'CONTRACT' AND contract_id IS NOT NULL AND supplier_id IS NULL) OR "
            "(owner_type = 'SUPPLIER' AND supplier_id IS NOT NULL AND contract_id IS NULL) OR "
            "(owner_type = 'LIBRARY' AND contract_id IS NULL AND supplier_id IS NULL)",
            name="ck_documents_owner_fk_match",
        ),
        sa.CheckConstraint(
            f"(owner_type = 'CONTRACT' AND doc_type IN ({_sql_in(_CONTRACT_DOC_TYPES)})) OR "
            f"(owner_type = 'SUPPLIER' AND doc_type IN ({_sql_in(_SUPPLIER_DOC_TYPES)})) OR "
            f"(owner_type = 'LIBRARY' AND doc_type IN ({_sql_in(_LIBRARY_DOC_TYPES)}))",
            name="ck_documents_doc_type_matches_owner",
        ),
        sa.CheckConstraint("current_version_no >= 1", name="ck_documents_current_version_positive"),
        schema=SCHEMA,
    )
    op.create_index("ix_documents_contract_id", "documents", ["contract_id"], schema=SCHEMA)
    op.create_index("ix_documents_supplier_id", "documents", ["supplier_id"], schema=SCHEMA)
    op.create_index(
        "ix_documents_owner_type_status", "documents", ["owner_type", "status"], schema=SCHEMA
    )

    op.create_table(
        "document_versions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.documents.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("version_no", sa.Integer, nullable=False),
        sa.Column("file_name", sa.String(255), nullable=False),
        sa.Column("mime_type", sa.String(120), nullable=False),
        sa.Column("size_bytes", sa.BigInteger, nullable=False),
        sa.Column("sha256", sa.CHAR(64), nullable=False),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column(
            "uploaded_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "uploaded_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("superseded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "extraction_status",
            postgresql.ENUM(
                "PENDING",
                "EXTRACTED",
                "NO_TEXT",
                "FAILED",
                name="extraction_status",
                schema=SCHEMA,
                create_type=False,
            ),
            nullable=False,
            server_default=sa.text("'PENDING'"),
        ),
        sa.Column("extraction_error", sa.String(500), nullable=True),
        sa.UniqueConstraint("document_id", "version_no", name="uq_document_versions_doc_version_no"),
        sa.CheckConstraint("version_no >= 1", name="ck_document_versions_version_no_positive"),
        sa.CheckConstraint(
            "size_bytes > 0 AND size_bytes <= 20971520",
            name="ck_document_versions_size_range",
        ),
        schema=SCHEMA,
    )
    op.create_index("ix_document_versions_sha256", "document_versions", ["sha256"], schema=SCHEMA)

    op.create_table(
        "document_files",
        sa.Column(
            "version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.document_versions.id", ondelete="RESTRICT"),
            primary_key=True,
        ),
        sa.Column("content", sa.LargeBinary, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "octet_length(content) > 0 AND octet_length(content) <= 20971520",
            name="ck_document_files_size_range",
        ),
        schema=SCHEMA,
    )

    op.create_table(
        "document_texts",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "source_kind",
            postgresql.ENUM(
                "CONTRACT_VERSION",
                "DOCUMENT_VERSION",
                name="document_source_kind",
                schema=SCHEMA,
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "contract_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.contract_versions.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "document_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.document_versions.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("page_no", sa.Integer, nullable=True),
        sa.Column("section", sa.String(200), nullable=True),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column(
            "extracted_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "(source_kind = 'CONTRACT_VERSION' AND contract_version_id IS NOT NULL "
            "AND document_version_id IS NULL) OR "
            "(source_kind = 'DOCUMENT_VERSION' AND document_version_id IS NOT NULL "
            "AND contract_version_id IS NULL)",
            name="ck_document_texts_source_fk_match",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_document_texts_contract_version_id",
        "document_texts",
        ["contract_version_id"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_document_texts_document_version_id",
        "document_texts",
        ["document_version_id"],
        schema=SCHEMA,
    )
    op.execute(
        f"CREATE INDEX ix_document_texts_text_trgm ON {SCHEMA}.document_texts "
        f"USING gin (text {SCHEMA}.gin_trgm_ops)"
    )

    op.add_column(
        "contract_versions",
        sa.Column(
            "extraction_status",
            postgresql.ENUM(
                "PENDING",
                "EXTRACTED",
                "NO_TEXT",
                "FAILED",
                name="extraction_status",
                schema=SCHEMA,
                create_type=False,
            ),
            nullable=False,
            server_default=sa.text("'PENDING'"),
        ),
        schema=SCHEMA,
    )
    op.add_column(
        "contract_versions",
        sa.Column("extraction_error", sa.String(500), nullable=True),
        schema=SCHEMA,
    )

    _update_notification_checks(_NEW_NOTIFICATION_EVENT_TYPES)

    op.execute(
        f"GRANT SELECT, INSERT, UPDATE ON {SCHEMA}.documents, {SCHEMA}.document_versions "
        "TO northstar_app"
    )
    op.execute(f"GRANT SELECT, INSERT ON {SCHEMA}.document_files TO northstar_app")
    op.execute(
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON {SCHEMA}.document_texts TO northstar_app"
    )


def downgrade() -> None:
    op.execute(
        f"DELETE FROM {SCHEMA}.notifications "  # noqa: S608
        "WHERE event_type IN ('COMPLIANCE_EXPIRING', 'COMPLIANCE_EXPIRED')"
    )
    op.execute(
        f"DELETE FROM {SCHEMA}.email_log "  # noqa: S608
        "WHERE event_type IN ('COMPLIANCE_EXPIRING', 'COMPLIANCE_EXPIRED')"
    )
    _update_notification_checks(_PREV_NOTIFICATION_EVENT_TYPES)

    op.drop_column("contract_versions", "extraction_error", schema=SCHEMA)
    op.drop_column("contract_versions", "extraction_status", schema=SCHEMA)

    op.drop_table("document_texts", schema=SCHEMA)
    op.drop_table("document_files", schema=SCHEMA)
    op.drop_table("document_versions", schema=SCHEMA)
    op.drop_table("documents", schema=SCHEMA)

    op.execute(f"DROP TYPE IF EXISTS {SCHEMA}.document_source_kind")
    op.execute(f"DROP TYPE IF EXISTS {SCHEMA}.extraction_status")
    op.execute(f"DROP TYPE IF EXISTS {SCHEMA}.document_status")
    op.execute(f"DROP TYPE IF EXISTS {SCHEMA}.document_type")
    op.execute(f"DROP TYPE IF EXISTS {SCHEMA}.document_owner_type")

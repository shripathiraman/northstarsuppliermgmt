"""CC-10 - Document chunks, conditional pgvector extension, and ingest status columns.

Revision ID: 0016_document_chunks_and_rag
Revises: 0015_documents_and_text_extraction
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0016_document_chunks_and_rag"
down_revision: str | Sequence[str] | None = "0015_documents_and_text_extraction"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "northstar"


def upgrade() -> None:
    with op.get_context().autocommit_block():
        for action in ("RAG_QUERY", "MCP_ACTION_CONFIRMED"):
            op.execute(f"ALTER TYPE {SCHEMA}.audit_action ADD VALUE IF NOT EXISTS '{action}'")

    has_vector = bool(
        op.get_bind()
        .execute(sa.text("SELECT 1 FROM pg_available_extensions WHERE name = 'vector'"))
        .scalar()
    )
    if has_vector:
        op.execute(f"CREATE EXTENSION IF NOT EXISTS vector SCHEMA {SCHEMA}")

    op.execute(
        f"CREATE TYPE {SCHEMA}.ingest_status AS ENUM ('PENDING', 'INDEXED', 'FAILED', 'SKIPPED')"
    )

    op.create_table(
        "document_chunks",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "document_text_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.document_texts.id", ondelete="CASCADE"),
            nullable=False,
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
        sa.Column(
            "chunk_strategy",
            sa.String(40),
            nullable=False,
            server_default=sa.text("'structure_recursive'"),
        ),
        sa.Column("chunk_index", sa.Integer, nullable=False),
        sa.Column("page_no", sa.Integer, nullable=True),
        sa.Column("section", sa.String(200), nullable=True),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("embedding_model", sa.String(100), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "(source_kind = 'CONTRACT_VERSION' AND contract_version_id IS NOT NULL "
            "AND document_version_id IS NULL) OR "
            "(source_kind = 'DOCUMENT_VERSION' AND document_version_id IS NOT NULL "
            "AND contract_version_id IS NULL)",
            name="ck_document_chunks_source_fk_match",
        ),
        sa.CheckConstraint("chunk_index >= 0", name="ck_document_chunks_index_nonneg"),
        schema=SCHEMA,
    )

    if has_vector:
        op.execute(f"ALTER TABLE {SCHEMA}.document_chunks ADD COLUMN embedding {SCHEMA}.vector(384)")
        op.execute(
            f"CREATE INDEX ix_document_chunks_embedding_hnsw ON {SCHEMA}.document_chunks "
            f"USING hnsw (embedding {SCHEMA}.vector_cosine_ops)"
        )

    op.create_index(
        "ix_document_chunks_document_text_id",
        "document_chunks",
        ["document_text_id"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_document_chunks_contract_version_id",
        "document_chunks",
        ["contract_version_id"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_document_chunks_document_version_id",
        "document_chunks",
        ["document_version_id"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_document_chunks_strategy",
        "document_chunks",
        ["chunk_strategy"],
        schema=SCHEMA,
    )
    op.execute(
        f"CREATE INDEX ix_document_chunks_text_trgm ON {SCHEMA}.document_chunks "
        f"USING gin (text {SCHEMA}.gin_trgm_ops)"
    )

    for table in ("contract_versions", "document_versions"):
        op.add_column(
            table,
            sa.Column(
                "ingest_status",
                postgresql.ENUM(
                    "PENDING",
                    "INDEXED",
                    "FAILED",
                    "SKIPPED",
                    name="ingest_status",
                    schema=SCHEMA,
                    create_type=False,
                ),
                nullable=False,
                server_default=sa.text("'PENDING'"),
            ),
            schema=SCHEMA,
        )
        op.add_column(
            table,
            sa.Column("ingest_error", sa.String(500), nullable=True),
            schema=SCHEMA,
        )

    op.execute(f"GRANT SELECT, INSERT, DELETE ON {SCHEMA}.document_chunks TO northstar_app")


def downgrade() -> None:
    for table in ("document_versions", "contract_versions"):
        op.drop_column(table, "ingest_error", schema=SCHEMA)
        op.drop_column(table, "ingest_status", schema=SCHEMA)

    op.drop_table("document_chunks", schema=SCHEMA)
    op.execute(f"DROP TYPE IF EXISTS {SCHEMA}.ingest_status")

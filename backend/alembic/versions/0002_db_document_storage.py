"""Move contract document bytes from local disk into northstar.contract_version_files.

Revision ID: 0002_db_document_storage
Revises: 0001_initial_northstar
Create Date: 2026-11-28
"""

import hashlib
from collections.abc import Sequence
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002_db_document_storage"
down_revision: str | Sequence[str] | None = "0001_initial_northstar"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "contract_version_files",
        sa.Column("version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "octet_length(content) > 0 AND octet_length(content) <= 20971520",
            name="ck_contract_version_files_contract_version_file_size_range",
        ),
        sa.ForeignKeyConstraint(
            ["version_id"],
            ["northstar.contract_versions.id"],
            name="fk_contract_version_files_version_id_contract_versions",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("version_id", name="pk_contract_version_files"),
        schema="northstar",
    )
    op.execute(
        "GRANT SELECT, INSERT ON northstar.contract_version_files TO northstar_app"
    )

    # Migrate any existing seeded files from backend/storage/ into PostgreSQL
    conn = op.get_bind()
    storage_root = (Path(__file__).resolve().parents[2] / "storage").resolve()
    rows = conn.execute(
        sa.text("SELECT id, storage_key, sha256 FROM northstar.contract_versions")
    ).mappings().all()

    for row in rows:
        file_path = (storage_root / row["storage_key"]).resolve()
        if not file_path.is_file():
            raise RuntimeError(
                f"Cannot migrate version {row['id']}: missing file at {file_path}"
            )
        payload = file_path.read_bytes()
        digest = hashlib.sha256(payload).hexdigest()
        if digest != row["sha256"]:
            raise RuntimeError(f"Checksum mismatch migrating version {row['id']}")
        conn.execute(
            sa.text(
                "INSERT INTO northstar.contract_version_files (version_id, content) "
                "VALUES (:vid, :content)"
            ),
            {"vid": row["id"], "content": payload},
        )

    op.drop_column("contract_versions", "storage_key", schema="northstar")


def downgrade() -> None:
    op.add_column(
        "contract_versions",
        sa.Column("storage_key", sa.String(length=512), nullable=True),
        schema="northstar",
    )
    op.execute(
        "UPDATE northstar.contract_versions "
        "SET storage_key = 'contracts/' || contract_id || '/v' || version_no || '/' || file_name"
    )
    op.alter_column("contract_versions", "storage_key", nullable=False, schema="northstar")
    op.execute("REVOKE ALL PRIVILEGES ON northstar.contract_version_files FROM northstar_app")
    op.drop_table("contract_version_files", schema="northstar")

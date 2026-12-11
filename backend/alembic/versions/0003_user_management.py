"""Add USER_CREATED/USER_UPDATED audit actions and case-insensitive user email index.

Revision ID: 0003_user_management
Revises: 0002_db_document_storage
Create Date: 2026-11-28
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003_user_management"
down_revision: str | Sequence[str] | None = "0002_db_document_storage"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE northstar.audit_action ADD VALUE IF NOT EXISTS 'USER_CREATED'")
        op.execute("ALTER TYPE northstar.audit_action ADD VALUE IF NOT EXISTS 'USER_UPDATED'")

    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_lower_email "
        "ON northstar.users (lower(email))"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS northstar.uq_users_lower_email")

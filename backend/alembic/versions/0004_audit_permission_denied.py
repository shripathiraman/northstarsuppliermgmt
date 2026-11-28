"""Add PERMISSION_DENIED audit action for failed 403/404 permission attempts.

Revision ID: 0004_audit_permission_denied
Revises: 0003_user_management
Create Date: 2026-11-28
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004_audit_permission_denied"
down_revision: str | Sequence[str] | None = "0003_user_management"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE northstar.audit_action ADD VALUE IF NOT EXISTS 'PERMISSION_DENIED'")


def downgrade() -> None:
    # PostgreSQL enum value removal is not supported in place.
    pass

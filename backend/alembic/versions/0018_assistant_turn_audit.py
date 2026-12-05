"""CC-11 - Add ASSISTANT_TURN audit action enum value.

Revision ID: 0018_assistant_turn_audit
Revises: 0017_document_chunks_rls
Create Date: 2026-12-05
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0018_assistant_turn_audit"
down_revision: str | Sequence[str] | None = "0017_document_chunks_rls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "northstar"


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute(f"ALTER TYPE {SCHEMA}.audit_action ADD VALUE IF NOT EXISTS 'ASSISTANT_TURN'")


def downgrade() -> None:
    # PostgreSQL enum value removal is not supported cleanly in-place; keep harmlessly.
    pass

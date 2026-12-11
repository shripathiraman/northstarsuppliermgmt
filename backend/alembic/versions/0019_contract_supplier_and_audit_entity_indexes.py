"""CC-15 - Index contracts.supplier_id and audit_events by entity.

PostgreSQL does not index foreign keys automatically. Supplier filters, Supplier 360
and the visibility joins filter on contracts.supplier_id; entity activity feeds filter
audit_events on (entity_type, entity_id) ordered by occurred_at.

Both indexes are built CONCURRENTLY, so they need an autocommit block.

Revision ID: 0019_contract_supplier_and_audit_entity_indexes
Revises: 0018_assistant_turn_audit
Create Date: 2026-12-05
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0019_contract_supplier_and_audit_entity_indexes"
down_revision: str | Sequence[str] | None = "0018_assistant_turn_audit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "northstar"


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute(
            f"CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_contracts_supplier_id "
            f"ON {SCHEMA}.contracts (supplier_id)"
        )
        op.execute(
            f"CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_audit_events_entity "
            f"ON {SCHEMA}.audit_events (entity_type, entity_id, occurred_at DESC)"
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute(f"DROP INDEX CONCURRENTLY IF EXISTS {SCHEMA}.ix_audit_events_entity")
        op.execute(f"DROP INDEX CONCURRENTLY IF EXISTS {SCHEMA}.ix_contracts_supplier_id")

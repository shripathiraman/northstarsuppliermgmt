"""CC-15 T1 - indexes added by migration 0019 (AC-24.21)."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.models import Contract
from app.core.audit import AuditEvent


async def _index_def(db: AsyncSession, name: str) -> str | None:
    return await db.scalar(
        text("SELECT indexdef FROM pg_indexes WHERE schemaname = 'northstar' AND indexname = :name"),
        {"name": name},
    )


async def test_ac_24_21_contract_supplier_index_exists(db_session: AsyncSession):
    indexdef = await _index_def(db_session, "ix_contracts_supplier_id")
    assert indexdef is not None
    assert "(supplier_id)" in indexdef


async def test_ac_24_21_audit_entity_index_exists(db_session: AsyncSession):
    indexdef = await _index_def(db_session, "ix_audit_events_entity")
    assert indexdef is not None
    assert "(entity_type, entity_id, occurred_at DESC)" in indexdef


def test_ac_24_21_models_declare_the_indexes():
    """Models and migrations stay in step, so autogenerate never proposes a drop."""
    assert "ix_contracts_supplier_id" in {ix.name for ix in Contract.__table__.indexes}
    assert "ix_audit_events_entity" in {ix.name for ix in AuditEvent.__table__.indexes}

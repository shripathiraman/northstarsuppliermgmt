"""Tests for MCP start_renewal confirmation gate, audit, and error passthrough (CC-10 T6)."""

import httpx
import pytest
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.models import Contract
from app.core.audit import AuditEvent
from app.core.database import get_db
from app.core.enums import AuditAction, ContractStatus, SupplierStatus
from app.main import app
from mcp_server.client import NorthstarApiClient, NorthstarApiError
from mcp_server.server import set_api_client, start_renewal


async def test_ac_21_start_renewal_preview_then_confirm_with_idempotency_and_audit(
    db_session: AsyncSession,
    auth_headers,
) -> None:
    c5 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0005"))
    assert c5 is not None
    c5.status = ContractStatus.ACTIVE
    await db_session.refresh(c5, ["supplier"])
    c5.supplier.status = SupplierStatus.ACTIVE
    await db_session.flush()

    # Wire MCP client directly to FastAPI app via ASGITransport
    transport = httpx.ASGITransport(app=app)
    api = NorthstarApiClient(
        base_url="http://test/api/v1",
        app_url="http://127.0.0.1:5173",
        email="admin@northstar.test",
        password="Northstar#2026",
        transport=transport,
    )
    # Pre-authenticate using test auth_headers helper so test does not depend on SEED_USER_PASSWORD
    hdrs = auth_headers("admin@northstar.test")
    api._token = hdrs["Authorization"].split(" ", 1)[1]

    # Wire FastAPI get_db to the rolled-back test session
    async def _override_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_db
    set_api_client(api)
    try:
        before_count = await db_session.scalar(
            select(func.count()).select_from(AuditEvent).where(AuditEvent.contract_id == c5.id)
        )

        # 1. Preview (confirm=False) -> no cycle created, no audit written
        preview = await start_renewal(
            "NS-2026-0005",
            "Renewal approaching notice deadline",
            confirm=False,
        )
        assert preview["confirmed"] is False
        assert "Preview only" in preview["preview"]
        after_preview_count = await db_session.scalar(
            select(func.count()).select_from(AuditEvent).where(AuditEvent.contract_id == c5.id)
        )
        assert after_preview_count == before_count

        # 2. Confirm (confirm=True) -> opens OPEN RENEWAL cycle + audits REVIEW_CYCLE_CREATED & MCP_ACTION_CONFIRMED
        idem_key = "mcp-renewal-test-001"
        created = await start_renewal(
            "NS-2026-0005",
            "Renewal approaching notice deadline",
            confirm=True,
            idempotency_key=idem_key,
        )
        assert created["confirmed"] is True
        assert created["status"] == "OPEN"
        assert created["purpose"] == "RENEWAL"
        assert "Open in Northstar:" in created["message"]

        # 3. Repeat with same idempotency_key -> same cycle_id, no duplicate
        replayed = await start_renewal(
            "NS-2026-0005",
            "Renewal approaching notice deadline",
            confirm=True,
            idempotency_key=idem_key,
        )
        assert replayed["cycle_id"] == created["cycle_id"]

        mcp_audit = await db_session.scalar(
            select(AuditEvent)
            .where(
                AuditEvent.contract_id == c5.id,
                AuditEvent.action == AuditAction.MCP_ACTION_CONFIRMED,
            )
            .order_by(desc(AuditEvent.occurred_at))
        )
        assert mcp_audit is not None
        assert mcp_audit.details.get("client") == "mcp"
        assert mcp_audit.details.get("tool") == "start_renewal"
    finally:
        set_api_client(None)
        app.dependency_overrides.clear()


async def test_ac_21_start_renewal_blocked_supplier_passes_through_422(
    db_session: AsyncSession,
    auth_headers,
) -> None:
    c5 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0005"))
    assert c5 is not None
    c5.status = ContractStatus.ACTIVE
    await db_session.refresh(c5, ["supplier"])
    c5.supplier.status = SupplierStatus.BLOCKED
    await db_session.flush()

    transport = httpx.ASGITransport(app=app)
    api = NorthstarApiClient(
        base_url="http://test/api/v1",
        email="admin@northstar.test",
        password="Northstar#2026",
        transport=transport,
    )
    api._token = auth_headers("admin@northstar.test")["Authorization"].split(" ", 1)[1]

    async def _override_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_db
    set_api_client(api)
    try:
        with pytest.raises(NorthstarApiError) as exc_info:
            await start_renewal(
                "NS-2026-0005",
                "Attempt on blocked supplier",
                confirm=True,
                idempotency_key="mcp-blocked-001",
            )
        assert exc_info.value.status_code == 422
        assert exc_info.value.code == "SUPPLIER_BLOCKED"
    finally:
        set_api_client(None)
        app.dependency_overrides.clear()

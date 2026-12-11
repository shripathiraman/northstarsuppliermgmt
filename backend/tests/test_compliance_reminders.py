"""Tests for CC-08 T4 supplier compliance expiry flags and 60/30/0-day reminders."""

from datetime import date, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import SupplierStatus
from app.documents.extraction import PDF_MIME
from app.notifications.models import EmailLog, Notification
from app.suppliers.models import Supplier
from seed import build_synthetic_pdf


@pytest.mark.asyncio
async def test_ac_19_11_compliance_expiring_deduped_and_expired_flag_preserves_status(
    client: AsyncClient,
    db_session: AsyncSession,
    auth_headers,
):
    supplier = await db_session.scalar(
        select(Supplier).where(Supplier.status == SupplierStatus.ACTIVE).limit(1)
    )
    assert supplier is not None
    orig_status = supplier.status
    orig_risk = supplier.risk_rating

    # Seed baseline frozen_clock is 2026-11-28
    today = date(2026, 11, 28)
    expiring_date = (today + timedelta(days=25)).isoformat()
    expired_date = (today - timedelta(days=5)).isoformat()

    # 1. Add certificate expiring in 25 days -> 30-day COMPLIANCE_EXPIRING milestone
    r1 = await client.post(
        "/api/v1/documents",
        headers=auth_headers("meera.iyer@northstar.test"),
        files={"file": ("iso_expiring.pdf", build_synthetic_pdf("ISO", "1", ["Valid"]), PDF_MIME)},
        data={
            "owner_type": "SUPPLIER",
            "supplier_id": str(supplier.id),
            "doc_type": "ISO_CERTIFICATE",
            "title": "ISO 27001 Expiring",
            "expiry_date": expiring_date,
        },
    )
    assert r1.status_code == 201

    # 2. Add expired insurance certificate -> COMPLIANCE_EXPIRED + compliance_expired=True
    r2 = await client.post(
        "/api/v1/documents",
        headers=auth_headers("meera.iyer@northstar.test"),
        files={"file": ("ins_expired.pdf", build_synthetic_pdf("INS", "1", ["Expired"]), PDF_MIME)},
        data={
            "owner_type": "SUPPLIER",
            "supplier_id": str(supplier.id),
            "doc_type": "INSURANCE_CERTIFICATE",
            "title": "Liability Insurance Expired",
            "expiry_date": expired_date,
        },
    )
    assert r2.status_code == 201

    # Run reminders twice -> idempotent (no duplicate notifications or emails)
    job1 = await client.post(
        "/api/v1/notifications/run-reminders",
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    assert job1.status_code == 200, job1.text
    notif_count_1 = await db_session.scalar(
        select(func.count(Notification.id)).where(
            Notification.event_type.in_(("COMPLIANCE_EXPIRING", "COMPLIANCE_EXPIRED"))
        )
    )
    email_count_1 = await db_session.scalar(
        select(func.count(EmailLog.id)).where(
            EmailLog.event_type.in_(("COMPLIANCE_EXPIRING", "COMPLIANCE_EXPIRED"))
        )
    )
    assert notif_count_1 >= 2
    assert email_count_1 == notif_count_1

    job2 = await client.post(
        "/api/v1/notifications/run-reminders",
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    assert job2.status_code == 200
    notif_count_2 = await db_session.scalar(
        select(func.count(Notification.id)).where(
            Notification.event_type.in_(("COMPLIANCE_EXPIRING", "COMPLIANCE_EXPIRED"))
        )
    )
    assert notif_count_2 == notif_count_1

    # Supplier list & overview show compliance_expired=True, status & risk unchanged
    sup_list = await client.get(
        "/api/v1/suppliers",
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    assert sup_list.status_code == 200
    row = next(s for s in sup_list.json()["items"] if s["id"] == str(supplier.id))
    assert row["compliance_expired"] is True
    assert row["status"] == orig_status.value
    assert row["risk_rating"] == (orig_risk.value if orig_risk else None)

    overview = await client.get(
        f"/api/v1/suppliers/{supplier.id}/overview",
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    assert overview.status_code == 200
    ov = overview.json()
    assert ov["compliance_expired"] is True
    assert len(ov["compliance"]["expired"]) == 1
    assert len(ov["compliance"]["expiring_60d"]) == 1

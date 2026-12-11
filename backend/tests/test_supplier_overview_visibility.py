"""Tests for CC-07 T3: Supplier 360 overview, visibility-safe counts, and activity (AC-18.x)."""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import select

from app.contracts.models import Contract
from app.core.enums import ContractCategory, ContractStatus, ContractType
from app.suppliers.models import Supplier
from app.users.models import User


async def test_ac_18_6_supplier_overview_and_list_counts_visibility_safe(
    client, auth_headers, db_session
):
    """AC-18.6: Supplier 360 overview and list counts exclude confidential contracts user cannot see."""
    daniel_hdr = auth_headers("daniel.weber@northstar.test")
    admin_hdr = auth_headers("admin@northstar.test")

    s7 = await db_session.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-0007"))
    assert s7 is not None

    # Daniel cannot see C7 (confidential) -> overview totals and list count are 0
    r_daniel = await client.get(f"/api/v1/suppliers/{s7.id}/overview", headers=daniel_hdr)
    assert r_daniel.status_code == 200
    d_data = r_daniel.json()
    assert d_data["contracts"] == []
    assert d_data["totals"]["visible_contract_count"] == 0
    assert d_data["totals"]["value_by_currency"] == []
    assert d_data["totals"]["next_notice_deadline"] is None
    assert d_data["totals"]["renewals_due_90d"] == 0
    assert d_data["totals"]["open_review_cycles"] == 0

    r_list_daniel = await client.get("/api/v1/suppliers?q=SUP-0007", headers=daniel_hdr)
    assert r_list_daniel.status_code == 200
    assert r_list_daniel.json()["items"][0]["visible_contract_count"] == 0

    # Admin sees C7 -> count 1, value_by_currency populated, open_review_cycles == 1
    r_admin = await client.get(f"/api/v1/suppliers/{s7.id}/overview", headers=admin_hdr)
    assert r_admin.status_code == 200
    a_data = r_admin.json()
    assert a_data["totals"]["visible_contract_count"] == 1
    assert len(a_data["contracts"]) == 1
    assert a_data["contracts"][0]["contract_ref"] == "NS-2026-0007"
    assert len(a_data["totals"]["value_by_currency"]) == 1
    assert a_data["totals"]["value_by_currency"][0]["currency"] == "EUR"
    assert a_data["totals"]["open_review_cycles"] == 1

    r_list_admin = await client.get("/api/v1/suppliers?q=SUP-0007", headers=admin_hdr)
    assert r_list_admin.status_code == 200
    assert r_list_admin.json()["items"][0]["visible_contract_count"] == 1


async def test_ac_18_6_value_grouped_per_currency_and_filters(
    client, auth_headers, db_session
):
    """AC-18.6: Supplier overview groups value per currency; list supports risk & status filters."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    owner = await db_session.scalar(select(User).where(User.email == "kavya.rao@northstar.test"))
    meera = await db_session.scalar(select(User).where(User.email == "meera.iyer@northstar.test"))
    assert owner is not None and meera is not None

    r_sup = await client.post(
        "/api/v1/suppliers",
        json={
            "name": "Nordlicht Equipment",
            "country": "DE",
            "category": "Equipment",
            "erp_reference": "ERP-VEND-10504",
        },
        headers=meera_hdr,
    )
    sup_id = r_sup.json()["id"]
    etag = r_sup.headers["ETag"]

    await client.patch(
        f"/api/v1/suppliers/{sup_id}",
        json={"risk_rating": "MEDIUM", "risk_note": "FX exposure"},
        headers={**meera_hdr, "If-Match": etag},
    )

    db_session.add_all(
        [
            Contract(
                contract_ref="NS-2026-9910",
                title="EUR Contract",
                supplier_id=sup_id,
                owner_user_id=owner.id,
                created_by_user_id=meera.id,
                contract_type=ContractType.LICENCE,
                category=ContractCategory.SOFTWARE,
                status=ContractStatus.ACTIVE,
                start_date=date(2026, 1, 1),
                expiry_date=date(2027, 2, 1),
                notice_period_days=30,
                value=Decimal("1000.00"),
                currency="EUR",
            ),
            Contract(
                contract_ref="NS-2026-9911",
                title="USD Contract",
                supplier_id=sup_id,
                owner_user_id=owner.id,
                created_by_user_id=meera.id,
                contract_type=ContractType.SERVICES,
                category=ContractCategory.SOFTWARE,
                status=ContractStatus.ACTIVE,
                start_date=date(2026, 1, 1),
                expiry_date=date(2027, 4, 1),
                notice_period_days=30,
                value=Decimal("2500.00"),
                currency="USD",
            ),
        ]
    )
    await db_session.flush()

    r_ov = await client.get(f"/api/v1/suppliers/{sup_id}/overview", headers=meera_hdr)
    assert r_ov.status_code == 200
    totals = r_ov.json()["totals"]
    assert totals["visible_contract_count"] == 2
    by_curr = {item["currency"]: Decimal(item["total"]) for item in totals["value_by_currency"]}
    assert by_curr == {"EUR": Decimal("1000.00"), "USD": Decimal("2500.00")}
    assert totals["next_notice_deadline"] == "2027-01-02"
    assert totals["renewals_due_90d"] == 1

    # Risk filter
    r_risk = await client.get("/api/v1/suppliers?risk=MEDIUM", headers=meera_hdr)
    assert r_risk.status_code == 200
    assert any(s["id"] == sup_id for s in r_risk.json()["items"])


async def test_ac_18_7_supplier_activity_feed_and_404(client, auth_headers):
    """AC-18.7: Every status and risk change appears in supplier activity newest-first."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")

    r_create = await client.post(
        "/api/v1/suppliers",
        json={"name": "Activity Vendor", "country": "LU", "category": "IT"},
        headers=meera_hdr,
    )
    sup_id = r_create.json()["id"]
    etag = r_create.headers["ETag"]

    r_app = await client.post(
        f"/api/v1/suppliers/{sup_id}/status",
        json={"status": "ACTIVE"},
        headers={**meera_hdr, "If-Match": etag},
    )
    etag = r_app.headers["ETag"]

    await client.patch(
        f"/api/v1/suppliers/{sup_id}",
        json={"risk_rating": "HIGH", "risk_note": "Audit finding"},
        headers={**meera_hdr, "If-Match": etag},
    )

    r_act = await client.get(f"/api/v1/suppliers/{sup_id}/activity", headers=meera_hdr)
    assert r_act.status_code == 200
    items = r_act.json()["items"]
    assert len(items) == 3
    actions = [i["action"] for i in items]
    assert actions[0] == "SUPPLIER_RISK_UPDATED"
    assert actions[1] == "SUPPLIER_STATUS_CHANGED"
    assert actions[2] == "SUPPLIER_CREATED"
    assert items[0]["actor"]["full_name"] == "Meera Iyer"

    r_404 = await client.get(f"/api/v1/suppliers/{uuid.uuid4()}/overview", headers=meera_hdr)
    assert r_404.status_code == 404

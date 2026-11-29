"""Tests for US-2, US-3, US-4, and US-5 (Summary, Buckets, List order, Search, Detail)."""

import time
from datetime import date, timedelta

from sqlalchemy import select

from app.auth.config import get_auth_settings
from app.contracts.models import Contract
from app.core.enums import ContractType
from app.suppliers.models import Supplier
from app.users.models import User


async def test_workspace_summary_counts_under_all(client, auth_headers, monkeypatch):
    """AC-2.1, AC-2.2, AC-2.12, AC-2.14: Summary counts match list totals for every user."""
    monkeypatch.setattr(get_auth_settings(), "visibility_mode", "ALL")
    expected_awaiting = {
        "meera.iyer@northstar.test": 2,
        "daniel.weber@northstar.test": 1,
        "sofia.marques@northstar.test": 1,
        "lucas.klein@northstar.test": 0,
        "kavya.rao@northstar.test": 0,
        "tom.becker@northstar.test": 0,
        "nina.patel@northstar.test": 1,
    }
    for email, exp_awaiting in expected_awaiting.items():
        hdr = auth_headers(email)
        summary = (await client.get("/api/v1/workspace/summary", headers=hdr)).json()
        assert summary["as_of"] == "2026-11-28"
        assert summary["due_soon"] == 3
        assert summary["at_risk"] == 2
        assert summary["awaiting_me"] == exp_awaiting

        # AC-2.14: tile counts equal list totals
        for bucket, count in [
            ("DUE_SOON", summary["due_soon"]),
            ("AWAITING_ME", summary["awaiting_me"]),
            ("AT_RISK", summary["at_risk"]),
        ]:
            lst = (await client.get(f"/api/v1/contracts?bucket={bucket}", headers=hdr)).json()
            assert lst["total"] == count


async def test_list_sort_order_and_expired_last(client, auth_headers):
    """AC-3.1, AC-2.9: Contracts sorted by nearest notice_deadline with expired C6 last."""
    resp = await client.get("/api/v1/contracts", headers=auth_headers("meera.iyer@northstar.test"))
    assert resp.status_code == 200
    refs = [item["contract_ref"] for item in resp.json()["items"]]
    assert refs == [
        "NS-2026-0008",  # C8: 2026-12-02
        "NS-2026-0002",  # C2: 2026-12-17
        "NS-2026-0004",  # C4: 2027-01-05
        "NS-2026-0001",  # C1: 2027-01-30
        "NS-2026-0003",  # C3: 2027-02-20
        "NS-2026-0005",  # C5: 2027-07-02
        "NS-2026-0006",  # C6: EXPIRED
    ]
    c6_item = resp.json()["items"][-1]
    assert c6_item["bucket"] == "EXPIRED"


async def test_bucket_boundary_dates(client, db_session, auth_headers):
    """AC-2.5, AC-2.6, AC-2.7, AC-2.8: Exact 30/31/90/91 and passed-notice boundaries."""
    today = date(2026, 11, 28)
    sup = await db_session.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-0001"))
    owner = await db_session.scalar(select(User).where(User.email == "kavya.rao@northstar.test"))
    assert sup is not None and owner is not None

    cases = [
        ("Boundary 30d", 30, "AT_RISK"),
        ("Boundary 31d", 31, "DUE_SOON"),
        ("Boundary 90d", 90, "DUE_SOON"),
        ("Boundary 91d", 91, None),
        ("Notice passed 5d", -5, "AT_RISK"),
    ]
    hdr = auth_headers("meera.iyer@northstar.test")
    for idx, (label, days_away, expected_bucket) in enumerate(cases, start=1):
        notice_deadline = today + timedelta(days=days_away)
        expiry = notice_deadline + timedelta(days=30)
        if expiry <= today:
            expiry = today + timedelta(days=10)
            notice_period = (expiry - notice_deadline).days
        else:
            notice_period = 30

        c = Contract(
            contract_ref=f"NS-2026-990{idx}",
            title=label,
            supplier_id=sup.id,
            owner_user_id=owner.id,
            contract_type=ContractType.SERVICES,
            start_date=date(2025, 1, 1),
            expiry_date=expiry,
            notice_period_days=notice_period,
        )
        db_session.add(c)
        await db_session.flush()

        detail = await client.get(f"/api/v1/contracts/{c.id}", headers=hdr)
        assert detail.status_code == 200
        body = detail.json()
        assert body["bucket"] == expected_bucket
        assert body["days_to_notice"] == days_away
        assert body["is_expired"] is False


async def test_search_matching_combined_filter_and_special_chars(client, auth_headers):
    """AC-4.1..AC-4.7: Search by supplier/ref/title, AND with bucket, <2 chars rejected, special chars safe."""
    hdr = auth_headers("meera.iyer@northstar.test")

    assert [i["contract_ref"] for i in (await client.get("/api/v1/contracts?q=apex", headers=hdr)).json()["items"]] == ["NS-2026-0008", "NS-2026-0001"]
    assert [i["contract_ref"] for i in (await client.get("/api/v1/contracts?q=NS-2026-0004", headers=hdr)).json()["items"]] == ["NS-2026-0004"]
    assert [i["contract_ref"] for i in (await client.get("/api/v1/contracts?q=LICENCE", headers=hdr)).json()["items"]] == ["NS-2026-0003"]

    # Combined with bucket
    r_combo = (await client.get("/api/v1/contracts?bucket=DUE_SOON&q=north", headers=hdr)).json()
    assert [i["contract_ref"] for i in r_combo["items"]] == ["NS-2026-0004"]

    # <2 chars rejected with 422
    r_short = await client.get("/api/v1/contracts?q=a", headers=hdr)
    assert r_short.status_code == 422
    assert r_short.json()["error"]["code"] == "VALIDATION_ERROR"

    # Special chars handled literally (AC-4.7)
    r_special = await client.get("/api/v1/contracts", params={"q": "%_'\";--"}, headers=hdr)
    assert r_special.status_code == 200
    assert r_special.json()["total"] == 0


async def test_contract_detail_and_activity(client, db_session, auth_headers):
    """AC-5.1..AC-5.6: Full contract detail, current version logic, and activity feed."""
    hdr = auth_headers("meera.iyer@northstar.test")
    c1 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0001"))
    c3 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0003"))
    c6 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0006"))
    assert c1 and c3 and c6

    d1 = (await client.get(f"/api/v1/contracts/{c1.id}", headers=hdr)).json()
    assert d1["owner"]["full_name"] == "Kavya Rao"
    assert d1["notice_deadline"] == "2027-01-30"
    assert d1["days_to_notice"] == 63
    assert d1["current_version"]["version_no"] == 3
    assert d1["current_version_is_approved"] is False
    assert d1["current_cycle"] is not None
    assert len(d1["current_cycle"]["steps"]) == 3

    # C3 has only DRAFT v1 -> current_version_is_approved is False
    d3 = (await client.get(f"/api/v1/contracts/{c3.id}", headers=hdr)).json()
    assert d3["current_version"]["version_no"] == 1
    assert d3["current_version_is_approved"] is False

    # C6 has no versions, no review cycles, no next action, and is expired
    d6 = (await client.get(f"/api/v1/contracts/{c6.id}", headers=hdr)).json()
    assert d6["current_version"] is None
    assert d6["current_cycle"] is None
    assert d6["review_cycles"] == []
    assert d6["next_action"] is None
    assert d6["is_expired"] is True

    act = await client.get(f"/api/v1/contracts/{c1.id}/activity?limit=10", headers=hdr)
    assert act.status_code == 200
    assert len(act.json()) >= 1


async def test_list_pagination(client, auth_headers):
    """AC-3.3: Server-side pagination returns requested page size and consistent total."""
    hdr = auth_headers("meera.iyer@northstar.test")
    p1 = (await client.get("/api/v1/contracts?page=1&size=2", headers=hdr)).json()
    p2 = (await client.get("/api/v1/contracts?page=2&size=2", headers=hdr)).json()
    p3 = (await client.get("/api/v1/contracts?page=3&size=2", headers=hdr)).json()

    assert p1["total"] == 7 and len(p1["items"]) == 2
    assert p2["total"] == 7 and len(p2["items"]) == 2
    assert p3["total"] == 7 and len(p3["items"]) == 2
    all_refs = [i["contract_ref"] for page in (p1, p2, p3) for i in page["items"]]
    assert len(set(all_refs)) == 6


async def test_workspace_summary_speed_with_1000_contracts(client, db_session, auth_headers):
    """AC-2.15: Workspace summary responds in under 500 ms with 1,000+ contracts."""
    sup = await db_session.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-0001"))
    owner = await db_session.scalar(select(User).where(User.email == "kavya.rao@northstar.test"))
    assert sup and owner

    bulk = [
        Contract(
            contract_ref=f"NS-2026-{2000 + i:04d}",
            title=f"Load Test Contract {i}",
            supplier_id=sup.id,
            owner_user_id=owner.id,
            contract_type=ContractType.SERVICES,
            start_date=date(2025, 1, 1),
            expiry_date=date(2027, 2, 1) + timedelta(days=i % 120),
            notice_period_days=30,
        )
        for i in range(1000)
    ]
    db_session.add_all(bulk)
    await db_session.flush()

    hdr = auth_headers("meera.iyer@northstar.test")
    start = time.perf_counter()
    resp = await client.get("/api/v1/workspace/summary", headers=hdr)
    elapsed = time.perf_counter() - start
    assert resp.status_code == 200
    assert elapsed < 0.5, f"Summary took {elapsed:.3f}s (>= 0.5s)"

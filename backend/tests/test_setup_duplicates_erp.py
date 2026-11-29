"""CC-01 backlog: resume unfinished setup, duplicate warning, simulated ERP lookup."""

import uuid

from sqlalchemy import select

from app.contracts.models import Contract
from app.core.audit import AuditEvent
from app.core.enums import AuditAction
from app.suppliers.erp import get_erp_settings
from app.suppliers.models import Supplier
from app.users.models import User


async def _supplier(db_session, code: str) -> Supplier:
    sup = await db_session.scalar(select(Supplier).where(Supplier.supplier_code == code))
    assert sup is not None
    return sup


async def _kavya(db_session) -> User:
    user = await db_session.scalar(select(User).where(User.email == "kavya.rao@northstar.test"))
    assert user is not None
    return user


def _contract_body(supplier_id, owner_id, **overrides):
    body = {
        "title": "Backlog Test Contract",
        "supplier_id": str(supplier_id),
        "owner_user_id": str(owner_id),
        "contract_type": "SUPPLY",
        "category": "EQUIPMENT",
        "start_date": "2026-01-01",
        "expiry_date": "2027-12-31",
        "notice_period_days": 60,
    }
    body.update(overrides)
    return body


# ---------- Resume unfinished setup ----------


async def test_ac_8_50_new_contract_without_document_or_approvers_is_setup_incomplete(
    client, db_session, auth_headers
):
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    sup = await _supplier(db_session, "SUP-0003")
    kavya = await _kavya(db_session)

    created = await client.post(
        "/api/v1/contracts", json=_contract_body(sup.id, kavya.id), headers=meera_hdr
    )
    assert created.status_code == 201
    assert created.json()["setup_incomplete"] is True

    listed = await client.get("/api/v1/contracts?q=Backlog Test", headers=meera_hdr)
    item = next(i for i in listed.json()["items"] if i["id"] == created.json()["id"])
    assert item["setup_incomplete"] is True


async def test_ac_8_51_complete_or_active_contracts_are_not_setup_incomplete(
    client, db_session, auth_headers
):
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    listed = await client.get("/api/v1/contracts", headers=meera_hdr)
    by_ref = {i["contract_ref"]: i for i in listed.json()["items"]}
    # C3: IN_REVIEW with a document and approvers
    assert by_ref["NS-2026-0003"]["setup_incomplete"] is False
    # C6: ACTIVE (expired) without document or approvers - not a setup case
    assert by_ref["NS-2026-0006"]["setup_incomplete"] is False


# ---------- Duplicate warning ----------


async def test_ac_8_52_duplicate_check_finds_same_supplier_and_type(
    client, db_session, auth_headers
):
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    apex = await _supplier(db_session, "SUP-0001")

    r = await client.get(
        f"/api/v1/contracts/duplicate-check?supplier_id={apex.id}&contract_type=SERVICES",
        headers=meera_hdr,
    )
    assert r.status_code == 200
    assert [d["contract_ref"] for d in r.json()] == ["NS-2026-0001"]


async def test_ac_8_53_duplicate_check_finds_similar_title_with_other_type(
    client, db_session, auth_headers
):
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    apex = await _supplier(db_session, "SUP-0001")

    r = await client.get(
        f"/api/v1/contracts/duplicate-check?supplier_id={apex.id}"
        "&contract_type=LICENCE&title=Apex IT Services Support Renewal 2027",
        headers=meera_hdr,
    )
    assert r.status_code == 200
    assert "NS-2026-0001" in [d["contract_ref"] for d in r.json()]


async def test_ac_8_54_duplicate_check_ignores_expired_contracts(client, db_session, auth_headers):
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    helix = await _supplier(db_session, "SUP-0006")  # C6 expired 15 Nov 2026

    r = await client.get(
        f"/api/v1/contracts/duplicate-check?supplier_id={helix.id}&contract_type=SUPPLY",
        headers=meera_hdr,
    )
    assert r.status_code == 200
    assert r.json() == []


async def test_ac_8_55_duplicate_check_never_reveals_confidential_contracts(
    client, db_session, auth_headers
):
    c7 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0007"))
    assert c7 is not None and c7.confidential is True
    url = f"/api/v1/contracts/duplicate-check?supplier_id={c7.supplier_id}&contract_type=SERVICES"

    meera = await client.get(url, headers=auth_headers("meera.iyer@northstar.test"))
    assert meera.status_code == 200
    assert meera.json() == []
    assert "Lexis" not in meera.text

    admin = await client.get(url, headers=auth_headers("admin@northstar.test"))
    assert [d["contract_ref"] for d in admin.json()] == ["NS-2026-0007"]


async def test_ac_8_56_duplicate_acknowledgement_is_audited(client, db_session, auth_headers):
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    apex = await _supplier(db_session, "SUP-0001")
    kavya = await _kavya(db_session)

    created = await client.post(
        "/api/v1/contracts",
        json=_contract_body(
            apex.id,
            kavya.id,
            title="Apex second support line",
            contract_type="SERVICES",
            category="IT_SERVICES",
            duplicate_acknowledged=True,
        ),
        headers=meera_hdr,
    )
    assert created.status_code == 201
    event = await db_session.scalar(
        select(AuditEvent).where(
            AuditEvent.contract_id == uuid.UUID(created.json()["id"]),
            AuditEvent.action == AuditAction.CONTRACT_CREATED,
        )
    )
    assert event is not None
    assert event.details["duplicate_acknowledged"] is True


async def test_ac_8_57_duplicate_check_is_procurement_and_admin_only(
    client, db_session, auth_headers
):
    apex = await _supplier(db_session, "SUP-0001")
    r = await client.get(
        f"/api/v1/contracts/duplicate-check?supplier_id={apex.id}&contract_type=SERVICES",
        headers=auth_headers("daniel.weber@northstar.test"),
    )
    assert r.status_code == 403


# ---------- Simulated ERP lookup ----------


async def test_ac_7_22_erp_search_marks_registered_suppliers(client, auth_headers):
    meera_hdr = auth_headers("meera.iyer@northstar.test")

    apex = await client.get("/api/v1/erp/suppliers?q=apex", headers=meera_hdr)
    assert apex.status_code == 200
    row = apex.json()[0]
    assert row["erp_reference"] == "ERP-VEND-10421"
    assert row["already_registered"] is True
    assert row["supplier_code"] == "SUP-0001"

    quantis = await client.get("/api/v1/erp/suppliers?q=quantis", headers=meera_hdr)
    assert quantis.json()[0]["already_registered"] is False


async def test_ac_7_23_supplier_from_erp_is_verified(client, auth_headers):
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    r = await client.post(
        "/api/v1/suppliers",
        json={
            "name": "Quantis Consulting",
            "country": "DE",
            "category": "Consulting",
            "erp_reference": "ERP-VEND-10503",
        },
        headers=meera_hdr,
    )
    assert r.status_code == 201
    assert r.json()["erp_verified"] is True


async def test_ac_7_24_manual_supplier_without_erp_is_unverified(client, auth_headers):
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    r = await client.post(
        "/api/v1/suppliers",
        json={"name": "Local Plumbing Sarl", "country": "LU", "category": "Facilities"},
        headers=meera_hdr,
    )
    assert r.status_code == 201
    assert r.json()["erp_verified"] is False


async def test_ac_7_25_erp_reference_must_exist(client, auth_headers):
    r = await client.post(
        "/api/v1/suppliers",
        json={
            "name": "Ghost Ltd",
            "country": "LU",
            "category": "IT",
            "erp_reference": "ERP-NOPE-1",
        },
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "ERP_REFERENCE_NOT_FOUND"


async def test_ac_7_26_name_and_country_must_match_erp(client, auth_headers):
    r = await client.post(
        "/api/v1/suppliers",
        json={
            "name": "Quantis Advisory",
            "country": "FR",
            "category": "Consulting",
            "erp_reference": "ERP-VEND-10503",
        },
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    assert r.status_code == 422
    body = r.json()["error"]
    assert body["code"] == "ERP_DATA_MISMATCH"
    assert {d["field"] for d in body["details"]} == {"name", "country"}


async def test_ac_7_27_erp_outage_returns_503(client, auth_headers, monkeypatch):
    monkeypatch.setattr(get_erp_settings(), "erp_mock_fail", True)
    meera_hdr = auth_headers("meera.iyer@northstar.test")

    search = await client.get("/api/v1/erp/suppliers?q=apex", headers=meera_hdr)
    assert search.status_code == 503
    assert search.json()["error"]["code"] == "ERP_UNAVAILABLE"

    create = await client.post(
        "/api/v1/suppliers",
        json={
            "name": "Pixelwerk Software",
            "country": "AT",
            "category": "Software",
            "erp_reference": "ERP-VEND-10506",
        },
        headers=meera_hdr,
    )
    assert create.status_code == 503


async def test_ac_7_28_erp_lookup_is_procurement_and_admin_only(client, auth_headers):
    r = await client.get(
        "/api/v1/erp/suppliers?q=apex", headers=auth_headers("sofia.marques@northstar.test")
    )
    assert r.status_code == 403

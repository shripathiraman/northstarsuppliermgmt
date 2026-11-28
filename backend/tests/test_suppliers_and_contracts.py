"""Tests for US-7 and US-8 (Supplier Management & Contract Creation APIs)."""

import uuid

from sqlalchemy import select

from app.models.contract import Contract
from app.models.supplier import Supplier
from app.models.user import User


def test_supplier_crud_duplicates_and_rbac(client, auth_headers):
    """AC-7.1..AC-7.9: Supplier create, search, duplicate checks, deactivate, and RBAC."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    legal_hdr = auth_headers("daniel.weber@northstar.test")

    # Legal cannot create (403)
    r_forbid = client.post(
        "/api/v1/suppliers",
        json={"name": "Beta Corp", "country": "LU", "category": "IT"},
        headers=legal_hdr,
    )
    assert r_forbid.status_code == 403
    assert r_forbid.json()["error"]["code"] == "FORBIDDEN"

    # Procurement creates supplier
    r_create = client.post(
        "/api/v1/suppliers",
        json={
            "name": "Beta Logistics",
            "country": "BE",
            "category": "Logistics",
            "erp_reference": "ERP-BETA-01",
            "contact_email": "ops@beta.test",
        },
        headers=meera_hdr,
    )
    assert r_create.status_code == 201
    sup = r_create.json()
    assert sup["supplier_code"].startswith("SUP-")
    assert sup["status"] == "ACTIVE"

    # Duplicate name + country (case-insensitive) -> 409 SUPPLIER_DUPLICATE
    r_dup = client.post(
        "/api/v1/suppliers",
        json={"name": "beta logistics", "country": "BE", "category": "Logistics"},
        headers=meera_hdr,
    )
    assert r_dup.status_code == 409
    assert r_dup.json()["error"]["code"] == "SUPPLIER_DUPLICATE"
    assert r_dup.json()["error"]["message"] == "A supplier with this name already exists in BE."

    # Duplicate ERP reference (including surrounding spaces) -> 409 ERP_REFERENCE_DUPLICATE
    r_erp = client.post(
        "/api/v1/suppliers",
        json={"name": "Gamma Co", "country": "FR", "category": "IT", "erp_reference": "  ERP-BETA-01  "},
        headers=meera_hdr,
    )
    assert r_erp.status_code == 409
    assert r_erp.json()["error"]["code"] == "ERP_REFERENCE_DUPLICATE"
    assert (
        r_erp.json()["error"]["message"]
        == "This ERP reference is already assigned to another supplier."
    )

    # Invalid country / email -> 422 VALIDATION_ERROR
    r_bad = client.post(
        "/api/v1/suppliers",
        json={"name": "Delta", "country": "Luxembourg", "category": "IT", "contact_email": "abc"},
        headers=meera_hdr,
    )
    assert r_bad.status_code == 422
    assert r_bad.json()["error"]["code"] == "VALIDATION_ERROR"

    # Deactivate supplier
    r_patch = client.patch(
        f"/api/v1/suppliers/{sup['id']}",
        json={"status": "INACTIVE"},
        headers=meera_hdr,
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["status"] == "INACTIVE"

    # List & search
    r_list = client.get("/api/v1/suppliers?q=beta&status=INACTIVE", headers=legal_hdr)
    assert r_list.status_code == 200
    assert r_list.json()["total"] == 1

    # AC-7.9: Unknown supplier returns 404 SUPPLIER_NOT_FOUND
    r_unknown = client.get(f"/api/v1/suppliers/{uuid.uuid4()}", headers=legal_hdr)
    assert r_unknown.status_code == 404
    assert r_unknown.json()["error"]["code"] == "SUPPLIER_NOT_FOUND"


def test_contract_create_update_and_validations(client, db_session, auth_headers):
    """AC-8.1..AC-8.8: Contract creation, notice_deadline recalc, validations, read-only fields, RBAC."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    finance_hdr = auth_headers("sofia.marques@northstar.test")

    sup = db_session.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-0001"))
    owner = db_session.scalar(select(User).where(User.email == "kavya.rao@northstar.test"))
    assert sup and owner

    # AC-8.8: Finance cannot create contract
    r_forbid = client.post(
        "/api/v1/contracts",
        json={
            "title": "Blocked Contract",
            "supplier_id": str(sup.id),
            "owner_user_id": str(owner.id),
            "contract_type": "SERVICES",
            "start_date": "2026-01-01",
            "expiry_date": "2027-01-01",
            "notice_period_days": 30,
        },
        headers=finance_hdr,
    )
    assert r_forbid.status_code == 403

    # AC-8.1: Create contract
    r_create = client.post(
        "/api/v1/contracts",
        json={
            "title": "New Test SLA",
            "supplier_id": str(sup.id),
            "owner_user_id": str(owner.id),
            "contract_type": "SLA",
            "start_date": "2024-04-01",
            "expiry_date": "2027-03-31",
            "notice_period_days": 60,
            "value": 50000,
            "currency": "EUR",
        },
        headers=meera_hdr,
    )
    assert r_create.status_code == 201
    created = r_create.json()
    assert created["contract_ref"].startswith("NS-2026-")
    assert created["notice_deadline"] == "2027-01-30"
    assert created["status"] == "DRAFT"

    # AC-8.2: Patch notice_period_days on C1 -> recalculates notice_deadline & moves to AT_RISK
    c1 = db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0001"))
    assert c1 is not None
    r_patch = client.patch(
        f"/api/v1/contracts/{c1.id}",
        json={"notice_period_days": 120},
        headers=meera_hdr,
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["notice_deadline"] == "2026-12-01"
    assert r_patch.json()["bucket"] == "AT_RISK"

    # AC-8.3: expiry_date <= start_date (equal or earlier) -> INVALID_DATE_RANGE on POST & PATCH
    for bad_start, bad_expiry in (
        ("2026-11-01", "2026-11-01"),
        ("2026-11-01", "2026-10-15"),
    ):
        r_bad_dates = client.post(
            "/api/v1/contracts",
            json={
                "title": "Bad Dates",
                "supplier_id": str(sup.id),
                "owner_user_id": str(owner.id),
                "contract_type": "SERVICES",
                "start_date": bad_start,
                "expiry_date": bad_expiry,
                "notice_period_days": 0,
            },
            headers=meera_hdr,
        )
        assert r_bad_dates.status_code == 422
        assert r_bad_dates.json()["error"]["code"] == "INVALID_DATE_RANGE"
        assert r_bad_dates.json()["error"]["message"] == "Expiry date must be after start date."
        assert r_bad_dates.json()["error"]["details"][0]["field"] == "expiry_date"

    r_patch_bad_dates = client.patch(
        f"/api/v1/contracts/{c1.id}",
        json={"start_date": "2028-01-01"},
        headers=meera_hdr,
    )
    assert r_patch_bad_dates.status_code == 422
    assert r_patch_bad_dates.json()["error"]["code"] == "INVALID_DATE_RANGE"

    # AC-8.4: notice_deadline < start_date -> NOTICE_BEFORE_START
    r_notice = client.post(
        "/api/v1/contracts",
        json={
            "title": "Notice Before Start",
            "supplier_id": str(sup.id),
            "owner_user_id": str(owner.id),
            "contract_type": "SERVICES",
            "start_date": "2026-11-01",
            "expiry_date": "2026-11-30",
            "notice_period_days": 60,
        },
        headers=meera_hdr,
    )
    assert r_notice.status_code == 422
    assert r_notice.json()["error"]["code"] == "NOTICE_BEFORE_START"

    # AC-8.6: Sending read-only notice_deadline -> 422 READ_ONLY_FIELD
    r_ro = client.patch(
        f"/api/v1/contracts/{c1.id}",
        json={"notice_deadline": "2027-01-01"},
        headers=meera_hdr,
    )
    assert r_ro.status_code == 422
    assert r_ro.json()["error"]["code"] == "READ_ONLY_FIELD"

    # AC-8.5: Inactive supplier -> 422 SUPPLIER_INACTIVE
    client.patch(f"/api/v1/suppliers/{sup.id}", json={"status": "INACTIVE"}, headers=meera_hdr)
    r_inactive = client.post(
        "/api/v1/contracts",
        json={
            "title": "Inactive Supplier Contract",
            "supplier_id": str(sup.id),
            "owner_user_id": str(owner.id),
            "contract_type": "SERVICES",
            "start_date": "2026-01-01",
            "expiry_date": "2027-01-01",
            "notice_period_days": 30,
        },
        headers=meera_hdr,
    )
    assert r_inactive.status_code == 422
    assert r_inactive.json()["error"]["code"] == "SUPPLIER_INACTIVE"

    # AC-8.5 (unknown supplier) & AC-8.7 (negative notice_period_days, invalid currency)
    r_unknown_sup = client.post(
        "/api/v1/contracts",
        json={
            "title": "Unknown Supplier Contract",
            "supplier_id": str(uuid.uuid4()),
            "owner_user_id": str(owner.id),
            "contract_type": "SERVICES",
            "start_date": "2026-01-01",
            "expiry_date": "2027-01-01",
            "notice_period_days": 30,
        },
        headers=meera_hdr,
    )
    assert r_unknown_sup.status_code == 422
    assert r_unknown_sup.json()["error"]["code"] == "SUPPLIER_NOT_FOUND"

    r_neg_notice = client.post(
        "/api/v1/contracts",
        json={
            "title": "Negative Notice",
            "supplier_id": str(sup.id),
            "owner_user_id": str(owner.id),
            "contract_type": "SERVICES",
            "start_date": "2026-01-01",
            "expiry_date": "2027-01-01",
            "notice_period_days": -1,
        },
        headers=meera_hdr,
    )
    assert r_neg_notice.status_code == 422
    assert r_neg_notice.json()["error"]["code"] == "VALIDATION_ERROR"

    r_bad_currency = client.post(
        "/api/v1/contracts",
        json={
            "title": "Bad Currency",
            "supplier_id": str(sup.id),
            "owner_user_id": str(owner.id),
            "contract_type": "SERVICES",
            "start_date": "2026-01-01",
            "expiry_date": "2027-01-01",
            "notice_period_days": 30,
            "currency": "EURO",
        },
        headers=meera_hdr,
    )
    assert r_bad_currency.status_code == 422
    assert r_bad_currency.json()["error"]["code"] == "VALIDATION_ERROR"

"""Tests for US-7 and US-8 (Supplier Management & Contract Creation APIs)."""

import uuid

from sqlalchemy import select

from app.contracts.models import Contract
from app.suppliers.models import Supplier
from app.users.models import User


async def test_supplier_crud_duplicates_and_rbac(client, auth_headers):
    """AC-7.1..AC-7.9: Supplier create, search, duplicate checks, deactivate, and RBAC."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    legal_hdr = auth_headers("daniel.weber@northstar.test")

    # Legal cannot create (403)
    r_forbid = await client.post(
        "/api/v1/suppliers",
        json={"name": "Beta Corp", "country": "LU", "category": "IT"},
        headers=legal_hdr,
    )
    assert r_forbid.status_code == 403
    assert r_forbid.json()["error"]["code"] == "FORBIDDEN"

    # Procurement creates supplier
    r_create = await client.post(
        "/api/v1/suppliers",
        json={
            "name": "Beta Logistics",
            "country": "BE",
            "category": "Logistics",
            "erp_reference": "ERP-VEND-10501",
            "contact_email": "ops@beta.test",
        },
        headers=meera_hdr,
    )
    assert r_create.status_code == 201
    sup = r_create.json()
    assert sup["supplier_code"].startswith("SUP-")
    assert sup["status"] == "ACTIVE"

    # Duplicate name + country (case-insensitive) -> 409 SUPPLIER_DUPLICATE
    r_dup = await client.post(
        "/api/v1/suppliers",
        json={"name": "beta logistics", "country": "BE", "category": "Logistics"},
        headers=meera_hdr,
    )
    assert r_dup.status_code == 409
    assert r_dup.json()["error"]["code"] == "SUPPLIER_DUPLICATE"
    assert r_dup.json()["error"]["message"] == "A supplier with this name already exists in BE."

    # Duplicate ERP reference (including surrounding spaces) -> 409 ERP_REFERENCE_DUPLICATE
    r_erp = await client.post(
        "/api/v1/suppliers",
        json={"name": "Gamma Co", "country": "FR", "category": "IT", "erp_reference": "  ERP-VEND-10501  "},
        headers=meera_hdr,
    )
    assert r_erp.status_code == 409
    assert r_erp.json()["error"]["code"] == "ERP_REFERENCE_DUPLICATE"
    assert (
        r_erp.json()["error"]["message"]
        == "This ERP reference is already assigned to another supplier."
    )

    # Invalid country / email -> 422 VALIDATION_ERROR
    r_bad = await client.post(
        "/api/v1/suppliers",
        json={"name": "Delta", "country": "Luxembourg", "category": "IT", "contact_email": "abc"},
        headers=meera_hdr,
    )
    assert r_bad.status_code == 422
    assert r_bad.json()["error"]["code"] == "VALIDATION_ERROR"

    # Deactivate supplier (use ETag from create response)
    r_patch = await client.patch(
        f"/api/v1/suppliers/{sup['id']}",
        json={"status": "INACTIVE"},
        headers={**meera_hdr, "If-Match": r_create.headers.get("ETag", f'"{sup["version"]}"')},
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["status"] == "INACTIVE"

    # List & search
    r_list = await client.get("/api/v1/suppliers?q=beta&status=INACTIVE", headers=legal_hdr)
    assert r_list.status_code == 200
    assert r_list.json()["total"] == 1

    # AC-7.9: Unknown supplier returns 404 SUPPLIER_NOT_FOUND
    r_unknown = await client.get(f"/api/v1/suppliers/{uuid.uuid4()}", headers=legal_hdr)
    assert r_unknown.status_code == 404
    assert r_unknown.json()["error"]["code"] == "SUPPLIER_NOT_FOUND"


async def test_supplier_country_iso_alpha2_validation(client, auth_headers):
    """Supplier country must be a valid ISO 3166-1 alpha-2 code on create and update."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")

    # Lowercase ISO code with surrounding whitespace is normalized and saved as uppercase alpha-2
    r_ok = await client.post(
        "/api/v1/suppliers",
        json={"name": "Nordic Freight", "country": " de ", "category": "Logistics"},
        headers=meera_hdr,
    )
    assert r_ok.status_code == 201
    sup_id = r_ok.json()["id"]
    assert r_ok.json()["country"] == "DE"

    # Blank country returns mandatory error message
    for blank_country in ("", "   "):
        r_blank_create = await client.post(
            "/api/v1/suppliers",
            json={"name": "Blank Country Co", "country": blank_country, "category": "IT"},
            headers=meera_hdr,
        )
        assert r_blank_create.status_code == 422
        err = r_blank_create.json()["error"]
        assert err["code"] == "VALIDATION_ERROR"
        assert err["details"] == [{"field": "country", "issue": "Country is mandatory."}]
        assert err["message"] == "Country is mandatory."

    # Non-ISO 2-letter codes, full country names, and 3-letter codes are rejected with ISO error
    for bad_country in ("XX", "ZZ", "EU", "UK", "Luxembourg", "LUX"):
        r_bad_create = await client.post(
            "/api/v1/suppliers",
            json={"name": f"Bad {bad_country}", "country": bad_country, "category": "IT"},
            headers=meera_hdr,
        )
        assert r_bad_create.status_code == 422
        err = r_bad_create.json()["error"]
        assert err["code"] == "VALIDATION_ERROR"
        assert err["details"] == [
            {
                "field": "country",
                "issue": "Country must be a valid ISO 3166-1 alpha-2 code (for example, LU, DE, US).",
            }
        ]
        assert err["message"] == "Country must be a valid ISO 3166-1 alpha-2 code (for example, LU, DE, US)."

    # PATCH also rejects blank/null and invalid ISO codes with the corresponding message
    for bad_patch, expected_msg in (
        ("", "Country is mandatory."),
        ("   ", "Country is mandatory."),
        (None, "Country is mandatory."),
        ("ZZ", "Country must be a valid ISO 3166-1 alpha-2 code (for example, LU, DE, US)."),
        ("Germany", "Country must be a valid ISO 3166-1 alpha-2 code (for example, LU, DE, US)."),
    ):
        r_bad_patch = await client.patch(
            f"/api/v1/suppliers/{sup_id}",
            json={"country": bad_patch},
            headers=meera_hdr,
        )
        assert r_bad_patch.status_code == 422
        err = r_bad_patch.json()["error"]
        assert err["code"] == "VALIDATION_ERROR"
        assert err["details"] == [{"field": "country", "issue": expected_msg}]

    # Valid PATCH updates country as uppercase ISO alpha-2
    r_sup_ver = await client.get(f"/api/v1/suppliers/{sup_id}", headers=meera_hdr)
    r_patch_ok = await client.patch(
        f"/api/v1/suppliers/{sup_id}",
        json={"country": "gb"},
        headers={**meera_hdr, "If-Match": r_sup_ver.headers.get("ETag", f'"{r_sup_ver.json()["version"]}"')},
    )
    assert r_patch_ok.status_code == 200
    assert r_patch_ok.json()["country"] == "GB"


async def test_contract_create_update_and_validations(client, db_session, auth_headers):
    """AC-8.1..AC-8.8: Contract creation, notice_deadline recalc, validations, read-only fields, RBAC."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    finance_hdr = auth_headers("sofia.marques@northstar.test")

    sup = await db_session.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-0001"))
    owner = await db_session.scalar(select(User).where(User.email == "kavya.rao@northstar.test"))
    assert sup and owner

    # AC-8.8: Finance cannot create contract
    r_forbid = await client.post(
        "/api/v1/contracts",
        json={
            "title": "Blocked Contract",
            "supplier_id": str(sup.id),
            "owner_user_id": str(owner.id),
            "contract_type": "SERVICES",
            "category": "IT_SERVICES",
            "start_date": "2026-01-01",
            "expiry_date": "2027-01-01",
            "notice_period_days": 30,
        },
        headers=finance_hdr,
    )
    assert r_forbid.status_code == 403

    # AC-8.1: Create contract
    r_create = await client.post(
        "/api/v1/contracts",
        json={
            "title": "New Test SLA",
            "supplier_id": str(sup.id),
            "owner_user_id": str(owner.id),
            "contract_type": "SLA",
            "category": "IT_SERVICES",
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
    c1 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0001"))
    assert c1 is not None
    c1_etag = (await client.get(f"/api/v1/contracts/{c1.id}", headers=meera_hdr)).headers.get("ETag", f'"{c1.version}"')
    r_patch = await client.patch(
        f"/api/v1/contracts/{c1.id}",
        json={"notice_period_days": 120},
        headers={**meera_hdr, "If-Match": c1_etag},
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["notice_deadline"] == "2026-12-01"
    assert r_patch.json()["bucket"] == "AT_RISK"

    # AC-8.3: expiry_date <= start_date (equal or earlier) -> INVALID_DATE_RANGE on POST & PATCH
    for bad_start, bad_expiry in (
        ("2026-11-01", "2026-11-01"),
        ("2026-11-01", "2026-10-15"),
    ):
        r_bad_dates = await client.post(
            "/api/v1/contracts",
            json={
                "title": "Bad Dates",
                "supplier_id": str(sup.id),
                "owner_user_id": str(owner.id),
                "contract_type": "SERVICES",
                "category": "IT_SERVICES",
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

    r_patch_bad_dates = await client.patch(
        f"/api/v1/contracts/{c1.id}",
        json={"start_date": "2028-01-01"},
        headers={**meera_hdr, "If-Match": r_patch.headers.get("ETag", f'"{r_patch.json()["version"]}"')},
    )
    assert r_patch_bad_dates.status_code == 422
    assert r_patch_bad_dates.json()["error"]["code"] == "INVALID_DATE_RANGE"

    # AC-8.4: notice_deadline < start_date -> NOTICE_BEFORE_START
    r_notice = await client.post(
        "/api/v1/contracts",
        json={
            "title": "Notice Before Start",
            "supplier_id": str(sup.id),
            "owner_user_id": str(owner.id),
            "contract_type": "SERVICES",
            "category": "IT_SERVICES",
            "start_date": "2026-11-01",
            "expiry_date": "2026-11-30",
            "notice_period_days": 60,
        },
        headers=meera_hdr,
    )
    assert r_notice.status_code == 422
    assert r_notice.json()["error"]["code"] == "NOTICE_BEFORE_START"

    # AC-8.6: Sending read-only notice_deadline -> 422 READ_ONLY_FIELD
    r_ro = await client.patch(
        f"/api/v1/contracts/{c1.id}",
        json={"notice_deadline": "2027-01-01"},
        headers=meera_hdr,
    )
    assert r_ro.status_code == 422
    assert r_ro.json()["error"]["code"] == "READ_ONLY_FIELD"

    # AC-8.5: Inactive supplier -> 422 SUPPLIER_INACTIVE
    sup_ver = (await client.get(f"/api/v1/suppliers/{sup.id}", headers=meera_hdr)).json()["version"]
    await client.patch(f"/api/v1/suppliers/{sup.id}", json={"status": "INACTIVE"}, headers={**meera_hdr, "If-Match": f'"{sup_ver}"'})
    r_inactive = await client.post(
        "/api/v1/contracts",
        json={
            "title": "Inactive Supplier Contract",
            "supplier_id": str(sup.id),
            "owner_user_id": str(owner.id),
            "contract_type": "SERVICES",
            "category": "IT_SERVICES",
            "start_date": "2026-01-01",
            "expiry_date": "2027-01-01",
            "notice_period_days": 30,
        },
        headers=meera_hdr,
    )
    assert r_inactive.status_code == 422
    assert r_inactive.json()["error"]["code"] == "SUPPLIER_INACTIVE"

    # AC-8.5 (unknown supplier) & AC-8.7 (negative notice_period_days, invalid currency)
    r_unknown_sup = await client.post(
        "/api/v1/contracts",
        json={
            "title": "Unknown Supplier Contract",
            "supplier_id": str(uuid.uuid4()),
            "owner_user_id": str(owner.id),
            "contract_type": "SERVICES",
            "category": "IT_SERVICES",
            "start_date": "2026-01-01",
            "expiry_date": "2027-01-01",
            "notice_period_days": 30,
        },
        headers=meera_hdr,
    )
    assert r_unknown_sup.status_code == 422
    assert r_unknown_sup.json()["error"]["code"] == "SUPPLIER_NOT_FOUND"

    r_neg_notice = await client.post(
        "/api/v1/contracts",
        json={
            "title": "Negative Notice",
            "supplier_id": str(sup.id),
            "owner_user_id": str(owner.id),
            "contract_type": "SERVICES",
            "category": "IT_SERVICES",
            "start_date": "2026-01-01",
            "expiry_date": "2027-01-01",
            "notice_period_days": -1,
        },
        headers=meera_hdr,
    )
    assert r_neg_notice.status_code == 422
    assert r_neg_notice.json()["error"]["code"] == "VALIDATION_ERROR"

    r_bad_currency = await client.post(
        "/api/v1/contracts",
        json={
            "title": "Bad Currency",
            "supplier_id": str(sup.id),
            "owner_user_id": str(owner.id),
            "contract_type": "SERVICES",
            "category": "IT_SERVICES",
            "start_date": "2026-01-01",
            "expiry_date": "2027-01-01",
            "notice_period_days": 30,
            "currency": "EURO",
        },
        headers=meera_hdr,
    )
    assert r_bad_currency.status_code == 422
    assert r_bad_currency.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_q65_contract_status_signed_and_active_preconditions(client, db_session, auth_headers):
    """Q65: SIGNED/ACTIVE require completed reviews, approved version, signed copy, and effective date."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    daniel_hdr = auth_headers("daniel.weber@northstar.test")

    sup = await db_session.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-0001"))
    owner = await db_session.scalar(select(User).where(User.email == "kavya.rao@northstar.test"))
    daniel = await db_session.scalar(select(User).where(User.email == "daniel.weber@northstar.test"))
    assert sup and owner and daniel

    # Cannot create a contract directly in SIGNED or ACTIVE
    for initial_status in ("SIGNED", "ACTIVE"):
        r_bad_create = await client.post(
            "/api/v1/contracts",
            json={
                "title": f"Bypass {initial_status}",
                "supplier_id": str(sup.id),
                "owner_user_id": str(owner.id),
                "contract_type": "SERVICES",
                "category": "IT_SERVICES",
                "status": initial_status,
                "start_date": "2026-11-01",
                "expiry_date": "2027-11-01",
                "notice_period_days": 30,
            },
            headers=meera_hdr,
        )
        assert r_bad_create.status_code == 422
        assert r_bad_create.json()["error"]["code"] == "INVALID_STATUS_TRANSITION"

    # Create contract in DRAFT
    r_create = await client.post(
        "/api/v1/contracts",
        json={
            "title": "Lifecycle Guarded SLA",
            "supplier_id": str(sup.id),
            "owner_user_id": str(owner.id),
            "contract_type": "SLA",
            "category": "IT_SERVICES",
            "start_date": "2026-11-01",
            "expiry_date": "2027-11-01",
            "notice_period_days": 30,
        },
        headers=meera_hdr,
    )
    assert r_create.status_code == 201
    cid = r_create.json()["id"]
    # Track the current ETag across all mutations
    current_etag = r_create.headers.get("ETag", f'"{r_create.json()["version"]}"')

    # Cannot PATCH to SIGNED or ACTIVE while reviews are missing/incomplete
    for target in ("SIGNED", "ACTIVE"):
        r_no_rev = await client.patch(
            f"/api/v1/contracts/{cid}",
            json={"status": target},
            headers={**meera_hdr, "If-Match": current_etag},
        )
        assert r_no_rev.status_code == 422
        assert r_no_rev.json()["error"]["code"] == "REVIEWS_INCOMPLETE"

    # Upload DRAFT document & assign Daniel as approver
    pdf_bytes = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
    r_draft = await client.post(
        f"/api/v1/contracts/{cid}/versions",
        data={"version_status": "DRAFT"},
        files={"file": ("sla_v1.pdf", pdf_bytes, "application/pdf")},
        headers={**meera_hdr, "If-Match": current_etag},
    )
    assert r_draft.status_code == 201
    # version upload bumps the ETag
    current_etag = r_draft.headers.get("ETag", current_etag)

    r_assign = await client.put(
        f"/api/v1/contracts/{cid}/approvers",
        json={
            "approvers": [
                {
                    "approver_user_id": str(daniel.id),
                    "approver_role": "LEGAL",
                    "sequence": 1,
                    "status": "IN_REVIEW",
                }
            ]
        },
        headers={**meera_hdr, "If-Match": current_etag},
    )
    assert r_assign.status_code == 200
    current_etag = r_assign.headers.get("ETag", current_etag)

    # Still blocked while Daniel's review is IN_REVIEW
    r_incomplete = await client.patch(
        f"/api/v1/contracts/{cid}",
        json={"status": "SIGNED"},
        headers={**meera_hdr, "If-Match": current_etag},
    )
    assert r_incomplete.status_code == 422
    assert r_incomplete.json()["error"]["code"] == "REVIEWS_INCOMPLETE"

    # Daniel approves -> v1 becomes APPROVED and contract moves to APPROVED
    r_done = await client.post(
        f"/api/v1/contracts/{cid}/approvers/decision",
        json={"decision": "DONE"},
        headers=daniel_hdr,
    )
    assert r_done.status_code == 200
    assert (await client.get(f"/api/v1/contracts/{cid}", headers=meera_hdr)).json()["status"] == "APPROVED"
    # Refresh ETag after approval (contract version bumped)
    current_etag = (await client.get(f"/api/v1/contracts/{cid}", headers=meera_hdr)).headers.get("ETag", current_etag)

    # Still blocked from SIGNED/ACTIVE without a signed copy
    r_no_signed = await client.patch(
        f"/api/v1/contracts/{cid}",
        json={"status": "SIGNED", "effective_date": "2026-11-28"},
        headers={**meera_hdr, "If-Match": current_etag},
    )
    assert r_no_signed.status_code == 422
    assert r_no_signed.json()["error"]["code"] == "SIGNED_COPY_REQUIRED"

    # Upload signed copy
    r_signed_ver = await client.post(
        f"/api/v1/contracts/{cid}/versions",
        data={"version_status": "DRAFT", "is_signed": "true", "note": "Countersigned PDF"},
        files={"file": ("sla_signed.pdf", pdf_bytes, "application/pdf")},
        headers={**meera_hdr, "If-Match": current_etag},
    )
    assert r_signed_ver.status_code == 201
    assert r_signed_ver.json()["is_signed"] is True
    current_etag = r_signed_ver.headers.get("ETag", current_etag)

    # Still blocked from SIGNED/ACTIVE without effective_date
    r_no_eff = await client.patch(
        f"/api/v1/contracts/{cid}",
        json={"status": "SIGNED"},
        headers={**meera_hdr, "If-Match": current_etag},
    )
    assert r_no_eff.status_code == 422
    assert r_no_eff.json()["error"]["code"] == "EFFECTIVE_DATE_REQUIRED"

    # Can set SIGNED with a future effective_date, but ACTIVE is blocked until effective_date <= today (2026-11-28)
    r_signed_ok = await client.patch(
        f"/api/v1/contracts/{cid}",
        json={"status": "SIGNED", "effective_date": "2026-12-15"},
        headers={**meera_hdr, "If-Match": current_etag},
    )
    assert r_signed_ok.status_code == 200
    assert r_signed_ok.json()["status"] == "SIGNED"
    assert r_signed_ok.json()["has_signed_copy"] is True
    current_etag = r_signed_ok.headers.get("ETag", f'"{r_signed_ok.json()["version"]}"')

    r_future_active = await client.patch(
        f"/api/v1/contracts/{cid}",
        json={"status": "ACTIVE"},
        headers={**meera_hdr, "If-Match": current_etag},
    )
    assert r_future_active.status_code == 422
    assert r_future_active.json()["error"]["code"] == "EFFECTIVE_DATE_IN_FUTURE"

    # Setting effective_date <= today allows transition to ACTIVE
    r_active_ok = await client.patch(
        f"/api/v1/contracts/{cid}",
        json={"status": "ACTIVE", "effective_date": "2026-11-28"},
        headers={**meera_hdr, "If-Match": current_etag},
    )
    assert r_active_ok.status_code == 200
    assert r_active_ok.json()["status"] == "ACTIVE"
    assert r_active_ok.json()["effective_date"] == "2026-11-28"


async def test_contract_category_and_source_reference(client, db_session, auth_headers):
    """Item 7 / Q53: fixed contract category (required on create) and optional https source link."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    sup = await db_session.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-0001"))
    owner = await db_session.scalar(select(User).where(User.email == "kavya.rao@northstar.test"))
    assert sup and owner

    base = {
        "title": "Category Test Contract",
        "supplier_id": str(sup.id),
        "owner_user_id": str(owner.id),
        "contract_type": "SERVICES",
        "start_date": "2026-01-01",
        "expiry_date": "2027-12-31",
        "notice_period_days": 60,
    }
    sharepoint = "https://northstar.sharepoint.com/sites/procurement/contracts/category-test"

    # Category is required on create
    r_missing = await client.post("/api/v1/contracts", json=base, headers=meera_hdr)
    assert r_missing.status_code == 422
    assert r_missing.json()["error"]["code"] == "VALIDATION_ERROR"
    assert any(d.get("field") == "category" for d in r_missing.json()["error"]["details"])

    # Category must be one of the fixed values
    r_bad_cat = await client.post(
        "/api/v1/contracts", json={**base, "category": "IT services"}, headers=meera_hdr
    )
    assert r_bad_cat.status_code == 422
    assert r_bad_cat.json()["error"]["code"] == "VALIDATION_ERROR"

    # Source reference must be an https link without spaces
    for bad_ref in ("http://northstar.sharepoint.com/x", "\\\\fileserver\\contracts", "https://a b"):
        r_bad_ref = await client.post(
            "/api/v1/contracts",
            json={**base, "category": "IT_SERVICES", "source_reference": bad_ref},
            headers=meera_hdr,
        )
        assert r_bad_ref.status_code == 422, bad_ref
        assert r_bad_ref.json()["error"]["code"] == "VALIDATION_ERROR"

    # Valid create returns both fields
    r_ok = await client.post(
        "/api/v1/contracts",
        json={**base, "category": "CONSULTING", "source_reference": sharepoint},
        headers=meera_hdr,
    )
    assert r_ok.status_code == 201
    created = r_ok.json()
    assert created["category"] == "CONSULTING"
    assert created["source_reference"] == sharepoint

    # Source reference is optional
    r_no_ref = await client.post(
        "/api/v1/contracts",
        json={**base, "title": "Category Test No Ref", "category": "OTHER"},
        headers=meera_hdr,
    )
    assert r_no_ref.status_code == 201
    assert r_no_ref.json()["source_reference"] is None

    # PATCH can change category and clear the source reference, but not clear category
    etag = r_ok.headers["ETag"]
    r_patch = await client.patch(
        f"/api/v1/contracts/{created['id']}",
        json={"category": "IT_SERVICES", "source_reference": None},
        headers={**meera_hdr, "If-Match": etag},
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["category"] == "IT_SERVICES"
    assert r_patch.json()["source_reference"] is None

    r_null_cat = await client.patch(
        f"/api/v1/contracts/{created['id']}",
        json={"category": None},
        headers={**meera_hdr, "If-Match": r_patch.headers["ETag"]},
    )
    assert r_null_cat.status_code == 422
    assert r_null_cat.json()["error"]["code"] == "VALIDATION_ERROR"

    # Existing seed contract has a category after migration backfill / seed
    c1 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0001"))
    assert c1 is not None
    r_c1 = await client.get(f"/api/v1/contracts/{c1.id}", headers=meera_hdr)
    assert r_c1.json()["category"] == "IT_SERVICES"

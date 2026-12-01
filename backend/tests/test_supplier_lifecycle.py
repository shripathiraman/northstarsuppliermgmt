"""Tests for CC-07 T1 & T2: Supplier lifecycle, risk rating, and blocking guards (AC-18.x)."""

from datetime import date
from decimal import Decimal

from sqlalchemy import select

from app.contracts.models import Contract
from app.core.audit import AuditEvent
from app.core.enums import (
    ApproverRole,
    AuditAction,
    ContractCategory,
    ContractStatus,
    ContractType,
    ReviewCyclePurpose,
    ReviewCycleStatus,
    ReviewStepStatus,
)
from app.reviews.models import ReviewCycle, ReviewStep
from app.suppliers.models import Supplier
from app.users.models import User


async def test_ac_18_1_starting_status_manual_vs_erp(client, auth_headers):
    """AC-18.1: Manual supplier starts ONBOARDING; ERP-verified supplier starts ACTIVE (S5)."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")

    r_manual = await client.post(
        "/api/v1/suppliers",
        json={"name": "Manual Newco", "country": "LU", "category": "IT"},
        headers=meera_hdr,
    )
    assert r_manual.status_code == 201
    assert r_manual.json()["status"] == "ONBOARDING"
    assert r_manual.json()["erp_verified"] is False

    r_erp = await client.post(
        "/api/v1/suppliers",
        json={
            "name": "Sentinel Security Services",
            "country": "LU",
            "category": "Facilities",
            "erp_reference": "ERP-VEND-10502",
        },
        headers=meera_hdr,
    )
    assert r_erp.status_code == 201
    assert r_erp.json()["status"] == "ACTIVE"
    assert r_erp.json()["erp_verified"] is True


async def test_ac_18_2_lifecycle_transitions_reasons_and_patch_compat(
    client, auth_headers, db_session
):
    """AC-18.2: Approve, Block, Unblock, Deactivate, Reactivate, reasons, and PATCH back-compat."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")

    r_create = await client.post(
        "/api/v1/suppliers",
        json={"name": "Lifecycle Supply", "country": "LU", "category": "Services"},
        headers=meera_hdr,
    )
    assert r_create.status_code == 201
    sup = r_create.json()
    sup_id = sup["id"]
    etag = r_create.headers["ETag"]

    # Disallowed: ONBOARDING -> BLOCKED -> 422 INVALID_SUPPLIER_TRANSITION
    r_bad_trans = await client.post(
        f"/api/v1/suppliers/{sup_id}/status",
        json={"status": "BLOCKED", "reason": "Trying to block before onboarding"},
        headers={**meera_hdr, "If-Match": etag},
    )
    assert r_bad_trans.status_code == 422
    assert r_bad_trans.json()["error"]["code"] == "INVALID_SUPPLIER_TRANSITION"

    # Disallowed in PATCH: ONBOARDING -> ACTIVE via PATCH -> 422 USE_STATUS_ENDPOINT
    r_patch_use = await client.patch(
        f"/api/v1/suppliers/{sup_id}",
        json={"status": "ACTIVE"},
        headers={**meera_hdr, "If-Match": etag},
    )
    assert r_patch_use.status_code == 422
    assert r_patch_use.json()["error"]["code"] == "USE_STATUS_ENDPOINT"

    # Approve: ONBOARDING -> ACTIVE (reason optional)
    r_approve = await client.post(
        f"/api/v1/suppliers/{sup_id}/status",
        json={"status": "ACTIVE"},
        headers={**meera_hdr, "If-Match": etag},
    )
    assert r_approve.status_code == 200
    assert r_approve.json()["status"] == "ACTIVE"
    etag = r_approve.headers["ETag"]

    # Block without reason or short reason -> 422 SUPPLIER_REASON_REQUIRED
    r_no_reason = await client.post(
        f"/api/v1/suppliers/{sup_id}/status",
        json={"status": "BLOCKED", "reason": "short"},
        headers={**meera_hdr, "If-Match": etag},
    )
    assert r_no_reason.status_code == 422
    assert r_no_reason.json()["error"]["code"] == "SUPPLIER_REASON_REQUIRED"

    # Block with valid reason
    r_block = await client.post(
        f"/api/v1/suppliers/{sup_id}/status",
        json={"status": "BLOCKED", "reason": "Repeated SLA breaches in Q4 2026"},
        headers={**meera_hdr, "If-Match": etag},
    )
    assert r_block.status_code == 200
    assert r_block.json()["status"] == "BLOCKED"
    assert r_block.json()["status_reason"] == "Repeated SLA breaches in Q4 2026"
    assert r_block.json()["status_changed_at"] is not None
    etag = r_block.headers["ETag"]

    # Unblock without reason -> 422 SUPPLIER_REASON_REQUIRED
    r_unblock_no = await client.post(
        f"/api/v1/suppliers/{sup_id}/status",
        json={"status": "ACTIVE"},
        headers={**meera_hdr, "If-Match": etag},
    )
    assert r_unblock_no.status_code == 422
    assert r_unblock_no.json()["error"]["code"] == "SUPPLIER_REASON_REQUIRED"

    # Unblock with valid reason
    r_unblock = await client.post(
        f"/api/v1/suppliers/{sup_id}/status",
        json={"status": "ACTIVE", "reason": "Remediation plan verified by Procurement"},
        headers={**meera_hdr, "If-Match": etag},
    )
    assert r_unblock.status_code == 200
    assert r_unblock.json()["status"] == "ACTIVE"
    etag = r_unblock.headers["ETag"]

    # Deactivate via status endpoint (requires reason)
    r_deact = await client.post(
        f"/api/v1/suppliers/{sup_id}/status",
        json={"status": "INACTIVE", "reason": "Contract ended and vendor retired"},
        headers={**meera_hdr, "If-Match": etag},
    )
    assert r_deact.status_code == 200
    assert r_deact.json()["status"] == "INACTIVE"
    etag = r_deact.headers["ETag"]

    # Reactivate via PATCH back-compat (ACTIVE <-> INACTIVE)
    r_react = await client.patch(
        f"/api/v1/suppliers/{sup_id}",
        json={"status": "ACTIVE"},
        headers={**meera_hdr, "If-Match": etag},
    )
    assert r_react.status_code == 200
    assert r_react.json()["status"] == "ACTIVE"
    etag = r_react.headers["ETag"]

    # Set risk rating + note via PATCH
    r_risk = await client.patch(
        f"/api/v1/suppliers/{sup_id}",
        json={"risk_rating": "HIGH", "risk_note": "Pending security questionnaire"},
        headers={**meera_hdr, "If-Match": etag},
    )
    assert r_risk.status_code == 200
    assert r_risk.json()["risk_rating"] == "HIGH"
    assert r_risk.json()["risk_note"] == "Pending security questionnaire"

    events = (
        await db_session.scalars(
            select(AuditEvent)
            .where(AuditEvent.entity_id == sup_id)
            .order_by(AuditEvent.occurred_at.asc())
        )
    ).all()
    actions = [e.action for e in events]
    assert AuditAction.SUPPLIER_STATUS_CHANGED in actions
    assert AuditAction.SUPPLIER_RISK_UPDATED in actions


async def test_ac_18_3_deactivate_refuses_live_contracts_visibility_safe(
    client, auth_headers, db_session
):
    """AC-18.3: Deactivate with live contracts -> 409 SUPPLIER_HAS_LIVE_CONTRACTS, visible refs only."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    admin_hdr = auth_headers("admin@northstar.test")

    # S7 (SUP-0007) has confidential contract C7 (NS-2026-0007), invisible to Meera, visible to Admin
    s7 = await db_session.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-0007"))
    assert s7 is not None

    r_meera = await client.post(
        f"/api/v1/suppliers/{s7.id}/status",
        json={"status": "INACTIVE", "reason": "Trying to deactivate vendor with hidden contract"},
        headers={**meera_hdr, "If-Match": f'"{s7.version}"'},
    )
    assert r_meera.status_code == 409
    assert r_meera.json()["error"]["code"] == "SUPPLIER_HAS_LIVE_CONTRACTS"
    # Meera must NOT see NS-2026-0007 in error details
    assert r_meera.json()["error"]["details"]["live_contract_refs"] == []

    r_admin = await client.post(
        f"/api/v1/suppliers/{s7.id}/status",
        json={"status": "INACTIVE", "reason": "Admin deactivation attempt on S7"},
        headers={**admin_hdr, "If-Match": f'"{s7.version}"'},
    )
    assert r_admin.status_code == 409
    assert "NS-2026-0007" in r_admin.json()["error"]["details"]["live_contract_refs"]


async def test_ac_18_4_blocked_supplier_guards(client, auth_headers, db_session):
    """AC-18.4: Blocked/Onboarding supplier cannot get new contracts; Blocked blocks AMENDMENT/RENEWAL/RENEW."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    owner = await db_session.scalar(select(User).where(User.email == "kavya.rao@northstar.test"))
    meera = await db_session.scalar(select(User).where(User.email == "meera.iyer@northstar.test"))
    assert owner is not None and meera is not None

    # Create manual supplier -> ONBOARDING -> cannot create contract
    r_onb = await client.post(
        "/api/v1/suppliers",
        json={"name": "Onboarding Vendor", "country": "LU", "category": "IT"},
        headers=meera_hdr,
    )
    onb_id = r_onb.json()["id"]
    r_c_onb = await client.post(
        "/api/v1/contracts",
        json={
            "title": "Should Fail Onboarding",
            "supplier_id": onb_id,
            "owner_user_id": str(owner.id),
            "contract_type": "SERVICES",
            "category": "IT_SERVICES",
            "start_date": "2026-01-01",
            "expiry_date": "2027-01-01",
            "notice_period_days": 30,
        },
        headers=meera_hdr,
    )
    assert r_c_onb.status_code == 422
    assert r_c_onb.json()["error"]["code"] == "SUPPLIER_INACTIVE"
    assert "ONBOARDING" in r_c_onb.json()["error"]["message"]

    # S5 (SUP-0005) is BLOCKED in seed (or let's block a fresh active supplier with an ACTIVE contract)
    r_sup = await client.post(
        "/api/v1/suppliers",
        json={
            "name": "Quantis Consulting",
            "country": "DE",
            "category": "Consulting",
            "erp_reference": "ERP-VEND-10503",
        },
        headers=meera_hdr,
    )
    sup_id = r_sup.json()["id"]
    sup_etag = r_sup.headers["ETag"]

    # Create an ACTIVE contract and an APPROVED RENEWAL cycle before blocking
    c = Contract(
        contract_ref="NS-2026-9901",
        title="Block Guard Test Contract",
        supplier_id=sup_id,
        owner_user_id=owner.id,
        created_by_user_id=meera.id,
        contract_type=ContractType.SERVICES,
        category=ContractCategory.IT_SERVICES,
        status=ContractStatus.ACTIVE,
        start_date=date(2026, 1, 1),
        expiry_date=date(2027, 6, 1),
        notice_period_days=30,
        value=Decimal("50000.00"),
        currency="EUR",
    )
    db_session.add(c)
    await db_session.flush()

    # Block the supplier
    r_blk = await client.post(
        f"/api/v1/suppliers/{sup_id}/status",
        json={"status": "BLOCKED", "reason": "Compliance investigation opened"},
        headers={**meera_hdr, "If-Match": sup_etag},
    )
    assert r_blk.status_code == 200

    # New contract on BLOCKED supplier -> 422 SUPPLIER_INACTIVE naming BLOCKED
    r_c_blk = await client.post(
        "/api/v1/contracts",
        json={
            "title": "Should Fail Blocked",
            "supplier_id": sup_id,
            "owner_user_id": str(owner.id),
            "contract_type": "SERVICES",
            "category": "IT_SERVICES",
            "start_date": "2026-01-01",
            "expiry_date": "2027-01-01",
            "notice_period_days": 30,
        },
        headers=meera_hdr,
    )
    assert r_c_blk.status_code == 422
    assert r_c_blk.json()["error"]["code"] == "SUPPLIER_INACTIVE"
    assert "BLOCKED" in r_c_blk.json()["error"]["message"]

    # Open AMENDMENT or RENEWAL cycle on BLOCKED supplier -> 422 SUPPLIER_BLOCKED
    for purpose in ("AMENDMENT", "RENEWAL"):
        r_cyc = await client.post(
            "/api/v1/review-cycles",
            json={"contract_id": str(c.id), "purpose": purpose},
            headers=meera_hdr,
        )
        assert r_cyc.status_code == 422
        assert r_cyc.json()["error"]["code"] == "SUPPLIER_BLOCKED"

    # Seed an APPROVED RENEWAL cycle on this contract, then test RENEW vs TERMINATE
    approved_cycle = ReviewCycle(
        contract_id=c.id,
        round_no=1,
        current_round=1,
        purpose=ReviewCyclePurpose.RENEWAL,
        status=ReviewCycleStatus.APPROVED,
        created_by=meera.id,
    )
    db_session.add(approved_cycle)
    await db_session.flush()
    db_session.add(
        ReviewStep(
            cycle_id=approved_cycle.id,
            role=ApproverRole.PROCUREMENT,
            sequence=1,
            status=ReviewStepStatus.APPROVED,
            reviewer_user_id=meera.id,
        )
    )
    await db_session.flush()

    r_renew = await client.post(
        f"/api/v1/review-cycles/{approved_cycle.id}/renewal-decision",
        json={
            "decision": "RENEW",
            "reason": "Attempt renew on blocked supplier",
            "new_expiry_date": "2028-06-01",
        },
        headers={**meera_hdr, "If-Match": f'"{approved_cycle.version}"'},
    )
    assert r_renew.status_code == 422
    assert r_renew.json()["error"]["code"] == "SUPPLIER_BLOCKED"

    # TERMINATE stays allowed (recorded by contract owner Kavya)
    kavya_hdr = auth_headers("kavya.rao@northstar.test")
    r_term = await client.post(
        f"/api/v1/review-cycles/{approved_cycle.id}/renewal-decision",
        json={"decision": "TERMINATE", "reason": "Exiting blocked supplier"},
        headers={**kavya_hdr, "If-Match": f'"{approved_cycle.version}"'},
    )
    assert r_term.status_code == 200
    assert r_term.json()["renewal_decision"] == "TERMINATE"


async def test_ac_18_5_non_write_roles_forbidden_and_audited(client, auth_headers, db_session):
    """AC-18.5: Non-write roles get 403 + PERMISSION_DENIED on status/risk changes."""
    legal_hdr = auth_headers("daniel.weber@northstar.test")
    s1 = await db_session.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-0001"))
    assert s1 is not None

    r_status = await client.post(
        f"/api/v1/suppliers/{s1.id}/status",
        json={"status": "BLOCKED", "reason": "Unauthorized block attempt"},
        headers={**legal_hdr, "If-Match": f'"{s1.version}"'},
    )
    assert r_status.status_code == 403

    r_risk = await client.patch(
        f"/api/v1/suppliers/{s1.id}",
        json={"risk_rating": "HIGH"},
        headers={**legal_hdr, "If-Match": f'"{s1.version}"'},
    )
    assert r_risk.status_code == 403

    denied = (
        await db_session.scalars(
            select(AuditEvent).where(AuditEvent.action == AuditAction.PERMISSION_DENIED)
        )
    ).all()
    assert len(denied) >= 2

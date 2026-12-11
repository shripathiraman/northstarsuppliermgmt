"""Comprehensive tests for CC-06 / US-16: Unified ReviewCycle workflow."""

import uuid

from sqlalchemy import select

from app.contracts.models import Contract
from app.core.audit import AuditEvent
from app.core.enums import (
    AuditAction,
    SupplierStatus,
)
from app.suppliers.models import Supplier
from app.users.models import User


async def _user(db_session, email: str) -> User:
    u = await db_session.scalar(select(User).where(User.email == email))
    assert u is not None
    return u


async def _contract(db_session, ref: str) -> Contract:
    c = await db_session.scalar(select(Contract).where(Contract.contract_ref == ref))
    assert c is not None
    return c


async def _create_draft_contract(
    client,
    db_session,
    headers: dict[str, str],
    *,
    category: str = "IT_SERVICES",
    value: float | None = 150000.0,
    uplift: str | None = "3% CPI cap",
    auto_renewal: bool = True,
) -> dict:
    sup = await db_session.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-0001"))
    owner = await _user(db_session, "kavya.rao@northstar.test")
    assert sup is not None
    payload: dict = {
        "title": f"CC06 Contract {uuid.uuid4().hex[:6]}",
        "supplier_id": str(sup.id),
        "owner_user_id": str(owner.id),
        "contract_type": "SERVICES",
        "category": category,
        "status": "DRAFT",
        "start_date": "2026-11-01",
        "expiry_date": "2027-06-30",
        "notice_period_days": 60,
        "uplift": uplift,
        "auto_renewal": auto_renewal,
    }
    if value is not None:
        payload["value"] = value
        payload["currency"] = "EUR"
    resp = await client.post("/api/v1/contracts", json=payload, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _upload_draft_pdf(client, cid: str, headers: dict[str, str], etag: str, note: str = "v1 draft") -> dict:
    pdf = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
    r = await client.post(
        f"/api/v1/contracts/{cid}/versions",
        data={"version_status": "DRAFT", "note": note},
        files={"file": (f"doc_{uuid.uuid4().hex[:4]}.pdf", pdf, "application/pdf")},
        headers={**headers, "If-Match": etag},
    )
    assert r.status_code == 201, r.text
    return r.json()


async def test_ac_16_1_entry_gate_required_roles_and_open_not_awaiting_me(
    client, db_session, auth_headers
):
    """AC-16.1..AC-16.4: Readiness gates Submit until version + required roles + valid due dates; OPEN not in Awaiting me."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    owner_hdr = auth_headers("kavya.rao@northstar.test")
    daniel_hdr = auth_headers("daniel.weber@northstar.test")
    daniel = await _user(db_session, "daniel.weber@northstar.test")
    sofia = await _user(db_session, "sofia.marques@northstar.test")
    lucas = await _user(db_session, "lucas.klein@northstar.test")

    # IT_SERVICES + 150000 (> 100k) -> requires LEGAL, FINANCE, SECURITY
    con = await _create_draft_contract(client, db_session, meera_hdr, category="IT_SERVICES", value=150000.0)
    cid = con["id"]

    # Null value on CONSULTING -> requires ONLY LEGAL (not FINANCE)
    con_null = await _create_draft_contract(client, db_session, meera_hdr, category="CONSULTING", value=None)
    r_null = await client.get(f"/api/v1/contracts/{con_null['id']}/review-cycles/current", headers=meera_hdr)
    assert r_null.status_code == 200
    assert r_null.json()["required_roles"] == ["LEGAL"]

    # Open cycle before document uploaded
    r_cycle = await client.post(
        "/api/v1/review-cycles",
        json={"contract_id": cid, "purpose": "INITIAL_APPROVAL"},
        headers={**owner_hdr, "Idempotency-Key": str(uuid.uuid4())},
    )
    assert r_cycle.status_code == 201, r_cycle.text
    cycle = r_cycle.json()
    assert cycle["status"] == "OPEN"

    # Notice deadline 2027-06-30 - 60d = 2027-05-01; buffer 14d -> 2027-04-17
    ready1 = (await client.get(f"/api/v1/contracts/{cid}/review-cycles/current", headers=meera_hdr)).json()
    assert ready1["can_submit"] is False
    assert ready1["required_roles"] == ["LEGAL", "FINANCE", "SECURITY"]
    assert ready1["suggested_due_date"] == "2027-04-17"
    assert any("document version" in r.lower() for r in ready1["blocking_reasons"])

    # Assign Legal ONLY (missing Finance + Security) without due_date yet
    r_s1 = await client.put(
        f"/api/v1/review-cycles/{cycle['id']}/steps",
        json={"steps": [{"reviewer_user_id": str(daniel.id), "role": "LEGAL", "sequence": 1}]},
        headers={**owner_hdr, "If-Match": r_cycle.headers["ETag"]},
    )
    assert r_s1.status_code == 200
    # Daniel's Awaiting me is STILL 1 (seed C1 only) because this cycle is OPEN, not submitted
    assert (await client.get("/api/v1/workspace/summary", headers=daniel_hdr)).json()["awaiting_me"] == 1

    # Submit while missing doc & roles -> 422 SUBMIT_PRECONDITIONS_NOT_MET
    r_fail = await client.post(
        f"/api/v1/review-cycles/{cycle['id']}/submit",
        headers={**owner_hdr, "If-Match": r_s1.headers["ETag"]},
    )
    assert r_fail.status_code == 422
    assert r_fail.json()["error"]["code"] == "SUBMIT_PRECONDITIONS_NOT_MET"

    # Upload document (auto-binds to OPEN cycle) and assign all 3 required roles with valid future due date
    await _upload_draft_pdf(client, cid, meera_hdr, f'"{con["version"]}"')
    r_s3 = await client.put(
        f"/api/v1/review-cycles/{cycle['id']}/steps",
        json={
            "steps": [
                {"reviewer_user_id": str(daniel.id), "role": "LEGAL", "sequence": 1, "due_date": "2027-04-17"},
                {"reviewer_user_id": str(sofia.id), "role": "FINANCE", "sequence": 2, "due_date": "2027-04-17"},
                {"reviewer_user_id": str(lucas.id), "role": "SECURITY", "sequence": 3, "due_date": "2027-04-17"},
            ]
        },
        headers={**owner_hdr, "If-Match": r_s1.headers["ETag"]},
    )
    assert r_s3.status_code == 200
    ready2 = (await client.get(f"/api/v1/contracts/{cid}/review-cycles/current", headers=meera_hdr)).json()
    assert ready2["can_submit"] is True
    assert ready2["blocking_reasons"] == []

    # Submit -> OPEN -> IN_REVIEW; step 1 IN_REVIEW, steps 2 & 3 PENDING
    r_sub = await client.post(
        f"/api/v1/review-cycles/{cycle['id']}/submit",
        headers={**owner_hdr, "If-Match": r_s3.headers["ETag"]},
    )
    assert r_sub.status_code == 200
    sub_body = r_sub.json()
    assert sub_body["status"] == "IN_REVIEW"
    assert [s["status"] for s in sub_body["steps"]] == ["IN_REVIEW", "PENDING", "PENDING"]

    # Sequential Awaiting me: Daniel +1 (now 2), Sofia unchanged (1), Lucas unchanged (0)
    assert (await client.get("/api/v1/workspace/summary", headers=daniel_hdr)).json()["awaiting_me"] == 2
    assert (await client.get("/api/v1/workspace/summary", headers=auth_headers("sofia.marques@northstar.test"))).json()["awaiting_me"] == 1
    assert (await client.get("/api/v1/workspace/summary", headers=auth_headers("lucas.klein@northstar.test"))).json()["awaiting_me"] == 0


async def test_ac_16_5_sequential_approve_reject_admin_block_and_delegation(
    client, db_session, auth_headers
):
    """AC-16.5..AC-16.12: Sequential approval advances step, out-of-turn blocked, Admin blocked 403, delegation audited, Reject terminal."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    daniel_hdr = auth_headers("daniel.weber@northstar.test")
    nina_hdr = auth_headers("nina.patel@northstar.test")
    sofia_hdr = auth_headers("sofia.marques@northstar.test")
    admin_hdr = auth_headers("admin@northstar.test")

    daniel = await _user(db_session, "daniel.weber@northstar.test")
    nina = await _user(db_session, "nina.patel@northstar.test")
    sofia = await _user(db_session, "sofia.marques@northstar.test")
    lucas = await _user(db_session, "lucas.klein@northstar.test")
    admin = await _user(db_session, "admin@northstar.test")

    con = await _create_draft_contract(client, db_session, meera_hdr, category="IT_SERVICES", value=120000.0)
    cid = con["id"]
    await _upload_draft_pdf(client, cid, meera_hdr, f'"{con["version"]}"', note="Initial SOW")

    cycle = (
        await client.post("/api/v1/review-cycles", json={"contract_id": cid, "purpose": "INITIAL_APPROVAL"}, headers=meera_hdr)
    ).json()
    r_steps = await client.put(
        f"/api/v1/review-cycles/{cycle['id']}/steps",
        json={
            "steps": [
                {"reviewer_user_id": str(daniel.id), "role": "LEGAL", "sequence": 1, "due_date": "2027-04-10"},
                {"reviewer_user_id": str(sofia.id), "role": "FINANCE", "sequence": 2, "due_date": "2027-04-12"},
                {"reviewer_user_id": str(lucas.id), "role": "SECURITY", "sequence": 3, "due_date": "2027-04-15"},
            ]
        },
        headers={**meera_hdr, "If-Match": f'"{cycle["version"]}"'},
    )
    r_sub = await client.post(
        f"/api/v1/review-cycles/{cycle['id']}/submit",
        headers={**meera_hdr, "If-Match": r_steps.headers["ETag"]},
    )
    assert r_sub.status_code == 200
    steps = r_sub.json()["steps"]
    s_legal, s_fin = steps[0]["id"], steps[1]["id"]
    etag = r_sub.headers["ETag"]

    # Out-of-turn Sofia (PENDING) cannot decide -> 409 STEP_NOT_ACTIVE
    r_oot = await client.post(
        f"/api/v1/review-cycles/{cycle['id']}/steps/{s_fin}/decision",
        json={"decision": "APPROVE"},
        headers={**sofia_hdr, "If-Match": etag},
    )
    assert r_oot.status_code == 409
    assert r_oot.json()["error"]["code"] == "STEP_NOT_ACTIVE"

    # Admin strictly blocked -> 403 ADMIN_CANNOT_APPROVE + audited PERMISSION_DENIED
    r_admin = await client.post(
        f"/api/v1/review-cycles/{cycle['id']}/steps/{s_legal}/decision",
        json={"decision": "APPROVE"},
        headers={**admin_hdr, "If-Match": etag},
    )
    assert r_admin.status_code == 403
    assert r_admin.json()["error"]["code"] == "ADMIN_CANNOT_APPROVE"
    denied = await db_session.scalar(
        select(AuditEvent).where(
            AuditEvent.action == AuditAction.PERMISSION_DENIED,
            AuditEvent.actor_user_id == admin.id,
            AuditEvent.contract_id == uuid.UUID(cid),
        )
    )
    assert denied is not None

    # Reviewer view returns key_terms (incl. uplift & auto_renewal), checklist, and zero recorded decisions yet
    view = (await client.get(f"/api/v1/review-cycles/{cycle['id']}/review-view", headers=daniel_hdr)).json()
    assert view["key_terms"]["uplift"] == "3% CPI cap"
    assert view["key_terms"]["auto_renewal"] is True
    assert [i["key"] for i in view["checklist"]] == ["liability", "termination", "data_protection"]
    assert view["recorded_decision_current_round"] is None

    # Delegate Legal step from Daniel -> Nina (same role LEGAL)
    r_del = await client.post(
        f"/api/v1/review-cycles/{cycle['id']}/steps/{s_legal}/delegate",
        json={"delegatee_user_id": str(nina.id), "reason": "Daniel on annual leave"},
        headers={**daniel_hdr, "If-Match": etag},
    )
    assert r_del.status_code == 200
    del_step = r_del.json()["steps"][0]
    assert del_step["reviewer_user_id"] == str(nina.id)
    assert del_step["delegated_from_user_id"] == str(daniel.id)
    etag = r_del.headers["ETag"]

    # Delegated reviewer Nina approves Legal with checklist -> advances step 2 (Sofia FINANCE) to IN_REVIEW
    r_nina = await client.post(
        f"/api/v1/review-cycles/{cycle['id']}/steps/{s_legal}/decision",
        json={
            "decision": "APPROVE",
            "checklist": {"liability": True, "termination": True, "data_protection": True},
        },
        headers={**nina_hdr, "If-Match": etag},
    )
    assert r_nina.status_code == 200
    assert [s["status"] for s in r_nina.json()["steps"]] == ["APPROVED", "IN_REVIEW", "PENDING"]
    etag = r_nina.headers["ETag"]

    # Sofia rejects -> REJECTED (terminal), contract returns to DRAFT
    r_rej = await client.post(
        f"/api/v1/review-cycles/{cycle['id']}/steps/{s_fin}/decision",
        json={
            "decision": "REJECT",
            "decision_category": "PRICING",
            "decision_reason": "Unit rate exceeds budget cap by 40%",
        },
        headers={**sofia_hdr, "If-Match": etag},
    )
    assert r_rej.status_code == 200
    assert r_rej.json()["status"] == "REJECTED"
    assert r_rej.json()["steps"][1]["status"] == "REJECTED"
    c_after_rej = (await client.get(f"/api/v1/contracts/{cid}", headers=meera_hdr)).json()
    assert c_after_rej["status"] == "DRAFT"

    # Resubmit blocked on REJECTED cycle -> 409
    r_resub_rej = await client.post(
        f"/api/v1/review-cycles/{cycle['id']}/resubmit",
        json={"step_responses": [{"step_id": s_fin, "owner_response": "Please reconsider"}]},
        headers={**meera_hdr, "If-Match": r_rej.headers["ETag"]},
    )
    assert r_resub_rej.status_code == 409


async def test_ac_16_13_return_resubmit_selective_rereview_and_signed_active(
    client, db_session, auth_headers
):
    """AC-16.13..AC-16.23: Return requires category+reason, resubmit requires version or response, selective reset keeps Finance APPROVED on doc-only change, signed copy -> ACTIVE."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    owner_hdr = auth_headers("kavya.rao@northstar.test")
    daniel_hdr = auth_headers("daniel.weber@northstar.test")
    sofia_hdr = auth_headers("sofia.marques@northstar.test")
    lucas_hdr = auth_headers("lucas.klein@northstar.test")

    daniel = await _user(db_session, "daniel.weber@northstar.test")
    sofia = await _user(db_session, "sofia.marques@northstar.test")
    lucas = await _user(db_session, "lucas.klein@northstar.test")

    con = await _create_draft_contract(client, db_session, meera_hdr, category="IT_SERVICES", value=180000.0)
    cid = con["id"]
    await _upload_draft_pdf(client, cid, meera_hdr, f'"{con["version"]}"', note="Initial v1")

    cycle = (
        await client.post("/api/v1/review-cycles", json={"contract_id": cid, "purpose": "INITIAL_APPROVAL"}, headers=owner_hdr)
    ).json()
    r_steps = await client.put(
        f"/api/v1/review-cycles/{cycle['id']}/steps",
        json={
            "steps": [
                {"reviewer_user_id": str(sofia.id), "role": "FINANCE", "sequence": 1, "due_date": "2027-04-10"},
                {"reviewer_user_id": str(daniel.id), "role": "LEGAL", "sequence": 2, "due_date": "2027-04-12"},
                {"reviewer_user_id": str(lucas.id), "role": "SECURITY", "sequence": 3, "due_date": "2027-04-15"},
            ]
        },
        headers={**owner_hdr, "If-Match": f'"{cycle["version"]}"'},
    )
    r_sub = await client.post(
        f"/api/v1/review-cycles/{cycle['id']}/submit",
        headers={**owner_hdr, "If-Match": r_steps.headers["ETag"]},
    )
    s_fin, s_legal, s_sec = [s["id"] for s in r_sub.json()["steps"]]

    # Step 1 Finance (Sofia) approves
    r_fin = await client.post(
        f"/api/v1/review-cycles/{cycle['id']}/steps/{s_fin}/decision",
        json={"decision": "APPROVE"},
        headers={**sofia_hdr, "If-Match": r_sub.headers["ETag"]},
    )
    assert r_fin.status_code == 200

    # Step 2 Legal (Daniel) returns with category + reason (missing category -> 422)
    r_bad_ret = await client.post(
        f"/api/v1/review-cycles/{cycle['id']}/steps/{s_legal}/decision",
        json={"decision": "RETURN", "decision_reason": "Missing indemnity cap"},
        headers={**daniel_hdr, "If-Match": r_fin.headers["ETag"]},
    )
    assert r_bad_ret.status_code == 422

    r_ret = await client.post(
        f"/api/v1/review-cycles/{cycle['id']}/steps/{s_legal}/decision",
        json={
            "decision": "RETURN",
            "decision_category": "LEGAL_TERMS",
            "decision_reason": "Missing liability cap in clause 9",
        },
        headers={**daniel_hdr, "If-Match": r_fin.headers["ETag"]},
    )
    assert r_ret.status_code == 200
    assert r_ret.json()["status"] == "RETURNED"

    # Resubmit without new version and without owner_response -> 422 RESUBMIT_RESPONSE_OR_VERSION_REQUIRED
    r_empty_resub = await client.post(
        f"/api/v1/review-cycles/{cycle['id']}/resubmit",
        json={"step_responses": []},
        headers={**owner_hdr, "If-Match": r_ret.headers["ETag"]},
    )
    assert r_empty_resub.status_code == 422
    assert r_empty_resub.json()["error"]["code"] == "RESUBMIT_RESPONSE_OR_VERSION_REQUIRED"

    # Upload new v2 draft + resubmit with response -> Legal + Security reset; Finance STAYS APPROVED (selective!)
    c_latest = (await client.get(f"/api/v1/contracts/{cid}", headers=meera_hdr)).json()
    v2 = await _upload_draft_pdf(client, cid, meera_hdr, f'"{c_latest["version"]}"', note="Added liability cap")
    r_resub = await client.post(
        f"/api/v1/review-cycles/{cycle['id']}/resubmit",
        json={
            "contract_version_id": v2["id"],
            "step_responses": [{"step_id": s_legal, "owner_response": "Capped liability at 12 months fees in v2"}],
        },
        headers={**owner_hdr, "If-Match": r_ret.headers["ETag"]},
    )
    assert r_resub.status_code == 200
    resub_body = r_resub.json()
    assert resub_body["current_round"] == 2
    assert resub_body["status"] == "IN_REVIEW"
    # Selective re-review: Finance stays APPROVED; Legal becomes IN_REVIEW; Security stays PENDING!
    by_role = {s["role"]: s for s in resub_body["steps"]}
    assert by_role["FINANCE"]["status"] == "APPROVED"
    assert by_role["LEGAL"]["status"] == "IN_REVIEW"
    assert by_role["SECURITY"]["status"] == "PENDING"

    # In Round 2, Daniel's reviewer screen shows NO stale Recorded: from Round 1, while history retains Round 1 return reason
    view_r2 = (await client.get(f"/api/v1/review-cycles/{cycle['id']}/review-view", headers=daniel_hdr)).json()
    assert view_r2["current_round"] == 2
    assert view_r2["recorded_decision_current_round"] is None
    assert any(
        ev["round_no"] == 1 and ev["decision"] == "RETURN" and "clause 9" in (ev["reason"] or "")
        for ev in view_r2["round_events"]
    )

    # Legal approves -> advances Security -> Security approves -> cycle APPROVED, contract APPROVED
    r_l2 = await client.post(
        f"/api/v1/review-cycles/{cycle['id']}/steps/{s_legal}/decision",
        json={"decision": "APPROVE"},
        headers={**daniel_hdr, "If-Match": r_resub.headers["ETag"]},
    )
    assert r_l2.status_code == 200
    r_sec2 = await client.post(
        f"/api/v1/review-cycles/{cycle['id']}/steps/{s_sec}/decision",
        json={"decision": "APPROVE"},
        headers={**lucas_hdr, "If-Match": r_l2.headers["ETag"]},
    )
    assert r_sec2.status_code == 200
    assert r_sec2.json()["status"] == "APPROVED"

    c_app = (await client.get(f"/api/v1/contracts/{cid}", headers=meera_hdr)).json()
    assert c_app["status"] == "APPROVED"
    assert c_app["current_version"]["id"] == v2["id"]
    assert c_app["current_version_is_approved"] is True

    # Signed copy upload -> O3 transitions contract straight to ACTIVE with effective_date = today (2026-11-28)
    pdf = b"%PDF-1.4\n%%EOF\n"
    r_signed = await client.post(
        f"/api/v1/contracts/{cid}/versions",
        data={"version_status": "DRAFT", "is_signed": "true", "note": "Executed copy"},
        files={"file": ("signed.pdf", pdf, "application/pdf")},
        headers={**meera_hdr, "If-Match": f'"{c_app["version"]}"'},
    )
    assert r_signed.status_code == 201
    c_act = (await client.get(f"/api/v1/contracts/{cid}", headers=meera_hdr)).json()
    assert c_act["status"] == "ACTIVE"
    assert c_act["effective_date"] == "2026-11-28"


async def test_ac_16_24_amendment_applies_terms_and_renewal_outcome_with_notice_proof(
    client, db_session, auth_headers
):
    """AC-16.24..AC-16.27: Amendment diff + auto-apply on approve; Renewal decision (self-guard) + notice proof + /review-cycles/due."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    owner_hdr = auth_headers("kavya.rao@northstar.test")
    daniel_hdr = auth_headers("daniel.weber@northstar.test")
    sofia_hdr = auth_headers("sofia.marques@northstar.test")
    lucas_hdr = auth_headers("lucas.klein@northstar.test")

    daniel = await _user(db_session, "daniel.weber@northstar.test")
    sofia = await _user(db_session, "sofia.marques@northstar.test")
    lucas = await _user(db_session, "lucas.klein@northstar.test")

    # 1. C8 (ACTIVE, IT_SERVICES, 120000 EUR, due within 4d): open RENEWAL cycle with proposed uplift & value
    c8 = await _contract(db_session, "NS-2026-0008")
    r_due = await client.get("/api/v1/review-cycles/due?days=30", headers=meera_hdr)
    assert r_due.status_code == 200
    assert any(item["contract_ref"] == "NS-2026-0008" for item in r_due.json())

    r_ren = await client.post(
        "/api/v1/review-cycles",
        json={
            "contract_id": str(c8.id),
            "purpose": "RENEWAL",
            "proposed_value": 132000,
            "proposed_currency": "EUR",
            "proposed_expiry_date": "2028-01-31",
            "proposed_uplift": "2% fixed",
            "proposed_auto_renewal": True,
            "change_summary": "1-year renewal at 2% uplift",
        },
        headers=owner_hdr,
    )
    assert r_ren.status_code == 201
    cy = r_ren.json()

    r_st = await client.put(
        f"/api/v1/review-cycles/{cy['id']}/steps",
        json={
            "steps": [
                {"reviewer_user_id": str(daniel.id), "role": "LEGAL", "sequence": 1, "due_date": "2026-12-01"},
                {"reviewer_user_id": str(sofia.id), "role": "FINANCE", "sequence": 2, "due_date": "2026-12-01"},
                {"reviewer_user_id": str(lucas.id), "role": "SECURITY", "sequence": 3, "due_date": "2026-12-01"},
            ]
        },
        headers={**owner_hdr, "If-Match": r_ren.headers["ETag"]},
    )
    assert r_st.status_code == 200
    r_sub = await client.post(
        f"/api/v1/review-cycles/{cy['id']}/submit",
        headers={**owner_hdr, "If-Match": r_st.headers["ETag"]},
    )
    assert r_sub.status_code == 200

    # Deterministic What changed diff in review-view shows uplift + value + auto_renewal
    rv = (await client.get(f"/api/v1/review-cycles/{cy['id']}/review-view", headers=daniel_hdr)).json()
    diff_fields = {d["field"] for d in rv["what_changed"]}
    assert {"value", "expiry_date", "uplift", "auto_renewal", "change_summary"}.issubset(diff_fields)

    etag = r_sub.headers["ETag"]
    for step, hdr in zip(r_sub.json()["steps"], (daniel_hdr, sofia_hdr, lucas_hdr), strict=True):
        dec = await client.post(
            f"/api/v1/review-cycles/{cy['id']}/steps/{step['id']}/decision",
            json={"decision": "APPROVE"},
            headers={**hdr, "If-Match": etag},
        )
        assert dec.status_code == 200
        etag = dec.headers["ETag"]

    # Self-decision guard: Daniel was a reviewer so cannot record renewal outcome -> 403
    r_self_dec = await client.post(
        f"/api/v1/review-cycles/{cy['id']}/renewal-decision",
        json={"decision": "RENEW", "reason": "Confirmed budget", "new_expiry_date": "2028-01-31"},
        headers={**daniel_hdr, "If-Match": etag},
    )
    assert r_self_dec.status_code == 403

    # Owner Kavya records RENEW -> contract expiry_date, value, uplift, auto_renewal updated
    r_dec = await client.post(
        f"/api/v1/review-cycles/{cy['id']}/renewal-decision",
        json={"decision": "RENEW", "reason": "Approved 12-month renewal", "new_expiry_date": "2028-01-31"},
        headers={**owner_hdr, "If-Match": etag},
    )
    assert r_dec.status_code == 200
    assert r_dec.json()["renewal_decision"] == "RENEW"
    c8_updated = (await client.get(f"/api/v1/contracts/{c8.id}", headers=meera_hdr)).json()
    assert c8_updated["expiry_date"] == "2028-01-31"
    assert c8_updated["value"] == 132000.0
    assert c8_updated["uplift"] == "2% fixed"
    assert c8_updated["auto_renewal"] is True

    # Record notice proof
    r_notice = await client.post(
        f"/api/v1/review-cycles/{cy['id']}/notice",
        json={
            "sent_at": "2026-11-29T12:00:00Z",
            "method": "EMAIL",
            "reference": "MSG-2026-8812",
        },
        headers={**owner_hdr, "If-Match": r_dec.headers["ETag"]},
    )
    assert r_notice.status_code == 200
    assert r_notice.json()["notice_method"] == "EMAIL"
    assert r_notice.json()["notice_on_time"] is True

    # 2. C5 (ACTIVE, FACILITIES, 64000 -> Legal only required): AMENDMENT auto-applies uplift & value on approve
    c5 = await _contract(db_session, "NS-2026-0005")
    await db_session.refresh(c5, ["supplier"])
    c5.supplier.status = SupplierStatus.ACTIVE
    await db_session.flush()
    r_amd = await client.post(
        "/api/v1/review-cycles",
        json={
            "contract_id": str(c5.id),
            "purpose": "AMENDMENT",
            "proposed_value": 68000,
            "proposed_currency": "EUR",
            "proposed_uplift": "CPI capped at 2.5%",
            "change_summary": "Add extra floor cleaning scope",
        },
        headers=meera_hdr,
    )
    assert r_amd.status_code == 201
    amd = r_amd.json()
    r_ast = await client.put(
        f"/api/v1/review-cycles/{amd['id']}/steps",
        json={"steps": [{"reviewer_user_id": str(daniel.id), "role": "LEGAL", "sequence": 1, "due_date": "2027-06-01"}]},
        headers={**meera_hdr, "If-Match": r_amd.headers["ETag"]},
    )
    r_asub = await client.post(
        f"/api/v1/review-cycles/{amd['id']}/submit",
        headers={**meera_hdr, "If-Match": r_ast.headers["ETag"]},
    )
    r_aok = await client.post(
        f"/api/v1/review-cycles/{amd['id']}/steps/{r_asub.json()['steps'][0]['id']}/decision",
        json={"decision": "APPROVE"},
        headers={**daniel_hdr, "If-Match": r_asub.headers["ETag"]},
    )
    assert r_aok.status_code == 200
    c5_after = (await client.get(f"/api/v1/contracts/{c5.id}", headers=meera_hdr)).json()
    assert c5_after["status"] == "ACTIVE"
    assert c5_after["value"] == 68000.0
    assert c5_after["uplift"] == "CPI capped at 2.5%"

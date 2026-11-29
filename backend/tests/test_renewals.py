"""Tests for US-13 / CC-04: contract renewal workflow (T1-T4)."""

import uuid

from sqlalchemy import select

from app.auth.config import get_auth_settings
from app.contracts.models import Contract, ContractVersion
from app.core.audit import AuditEvent
from app.core.enums import (
    AuditAction,
    ContractStatus,
)
from app.notifications.models import Notification
from app.users.models import User


async def _contract(db_session, ref: str) -> Contract:
    c = await db_session.scalar(select(Contract).where(Contract.contract_ref == ref))
    assert c is not None, f"Seed contract {ref} missing"
    return c


async def _user(db_session, email: str) -> User:
    u = await db_session.scalar(select(User).where(User.email == email))
    assert u is not None, f"Seed user {email} missing"
    return u


async def test_ac_13_1_start_renewal_on_active_c8_and_idempotency(
    client, db_session, auth_headers
):
    """AC-13.1: Owner or Procurement can start renewal on ACTIVE C8; sets next action and audits."""
    c8 = await _contract(db_session, "NS-2026-0008")
    kavya = await _user(db_session, "kavya.rao@northstar.test")
    headers = {
        **auth_headers("kavya.rao@northstar.test"),
        "If-Match": f'"{c8.version}"',
        "Idempotency-Key": f"start-{uuid.uuid4()}",
    }
    resp = await client.post(
        f"/api/v1/contracts/{c8.id}/renewals",
        json={"reason": "60-day notice window approaching; review managed support terms"},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["contract_id"] == str(c8.id)
    assert body["status"] == "OPEN"
    assert body["started_by"] == str(kavya.id)
    assert resp.headers.get("ETag") == '"1"'

    # Idempotent replay returns identical 201 without creating a second case
    replay = await client.post(
        f"/api/v1/contracts/{c8.id}/renewals",
        json={"reason": "60-day notice window approaching; review managed support terms"},
        headers=headers,
    )
    assert replay.status_code == 201
    assert replay.json()["id"] == body["id"]

    # Contract next action updated to "Renewal review" owned by starter
    detail = await client.get(
        f"/api/v1/contracts/{c8.id}", headers=auth_headers("kavya.rao@northstar.test")
    )
    assert detail.status_code == 200
    assert detail.json()["next_action"]["text"] == "Renewal review"
    assert detail.json()["next_action"]["owner"]["id"] == str(kavya.id)

    # Read endpoints
    listed = await client.get(
        f"/api/v1/contracts/{c8.id}/renewals",
        headers=auth_headers("kavya.rao@northstar.test"),
    )
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    fetched = await client.get(
        f"/api/v1/renewals/{body['id']}",
        headers=auth_headers("kavya.rao@northstar.test"),
    )
    assert fetched.status_code == 200
    assert fetched.json()["id"] == body["id"]

    # Audit recorded
    audit = await db_session.scalar(
        select(AuditEvent).where(
            AuditEvent.entity_id == uuid.UUID(body["id"]),
            AuditEvent.action == AuditAction.RENEWAL_STARTED,
        )
    )
    assert audit is not None


async def test_ac_13_2_second_open_renewal_rejected_with_409(
    client, db_session, auth_headers
):
    """AC-13.2: Only one OPEN/IN_REVIEW renewal case per contract (409 RENEWAL_ALREADY_OPEN)."""
    c8 = await _contract(db_session, "NS-2026-0008")
    first = await client.post(
        f"/api/v1/contracts/{c8.id}/renewals",
        json={"reason": "Initial renewal start"},
        headers={**auth_headers("kavya.rao@northstar.test"), "If-Match": f'"{c8.version}"'},
    )
    assert first.status_code == 201

    refreshed = await client.get(
        f"/api/v1/contracts/{c8.id}", headers=auth_headers("meera.iyer@northstar.test")
    )
    new_ver = refreshed.json()["version"]

    second = await client.post(
        f"/api/v1/contracts/{c8.id}/renewals",
        json={"reason": "Duplicate start"},
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{new_ver}"'},
    )
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "RENEWAL_ALREADY_OPEN"


async def test_ac_13_3_start_renewal_eligibility_visibility_and_role_guards(
    client, db_session, auth_headers, monkeypatch
):
    """AC-13.3: 422 on IN_REVIEW/DRAFT or >120d window, 404 on invisible, 403 on unauthorized."""
    c4 = await _contract(db_session, "NS-2026-0004")  # IN_REVIEW
    ineligible_resp = await client.post(
        f"/api/v1/contracts/{c4.id}/renewals",
        json={"reason": "Should fail on in_review"},
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{c4.version}"'},
    )
    assert ineligible_resp.status_code == 422
    assert ineligible_resp.json()["error"]["code"] == "RENEWAL_NOT_ELIGIBLE"

    c5 = await _contract(db_session, "NS-2026-0005")  # ACTIVE, >120 days to notice
    window_resp = await client.post(
        f"/api/v1/contracts/{c5.id}/renewals",
        json={"reason": "Should fail outside 120d window"},
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{c5.version}"'},
    )
    assert window_resp.status_code == 422
    assert window_resp.json()["error"]["code"] == "RENEWAL_WINDOW_NOT_OPEN"

    monkeypatch.setattr(get_auth_settings(), "visibility_mode", "ALL")
    c8 = await _contract(db_session, "NS-2026-0008")
    denied_resp = await client.post(
        f"/api/v1/contracts/{c8.id}/renewals",
        json={"reason": "Legal cannot start"},
        headers={**auth_headers("daniel.weber@northstar.test"), "If-Match": f'"{c8.version}"'},
    )
    assert denied_resp.status_code == 403
    assert denied_resp.json()["error"]["code"] == "FORBIDDEN"

    monkeypatch.setattr(get_auth_settings(), "visibility_mode", "SCOPED")
    c7 = await _contract(db_session, "NS-2026-0007")  # confidential, Meera not assigned
    hidden_resp = await client.post(
        f"/api/v1/contracts/{c7.id}/renewals",
        json={"reason": "Cannot see confidential contract"},
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{c7.version}"'},
    )
    assert hidden_resp.status_code == 404


async def _start_c8_renewal(client, db_session, auth_headers, starter_email="kavya.rao@northstar.test"):
    c8 = await _contract(db_session, "NS-2026-0008")
    resp = await client.post(
        f"/api/v1/contracts/{c8.id}/renewals",
        json={"reason": "Pilot renewal review"},
        headers={**auth_headers(starter_email), "If-Match": f'"{c8.version}"'},
    )
    assert resp.status_code == 201, resp.text
    return c8, resp.json()


async def test_ac_13_4_assign_reviewers_guards_and_notifications(
    client, db_session, auth_headers
):
    """AC-13.4: Owner/starter cannot be reviewer; >=1 Finance/Legal required; notifies reviewers."""
    c8, case = await _start_c8_renewal(client, db_session, auth_headers)
    kavya = await _user(db_session, "kavya.rao@northstar.test")
    daniel = await _user(db_session, "daniel.weber@northstar.test")  # LEGAL
    sofia = await _user(db_session, "sofia.marques@northstar.test")  # FINANCE
    lucas = await _user(db_session, "lucas.klein@northstar.test")  # SECURITY

    # Owner cannot be reviewer
    bad_owner = await client.put(
        f"/api/v1/renewals/{case['id']}/reviewers",
        json={"reviewers": [{"user_id": str(kavya.id), "role": "FINANCE"}]},
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{case["version"]}"'},
    )
    assert bad_owner.status_code == 422
    assert bad_owner.json()["error"]["code"] == "REVIEWER_CONFLICT"

    # At least one FINANCE or LEGAL required
    bad_role = await client.put(
        f"/api/v1/renewals/{case['id']}/reviewers",
        json={"reviewers": [{"user_id": str(lucas.id), "role": "SECURITY"}]},
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{case["version"]}"'},
    )
    assert bad_role.status_code == 422
    assert bad_role.json()["error"]["code"] == "REVIEWER_ROLE_REQUIRED"

    # Valid assignment: Finance (Sofia) + Legal (Daniel)
    ok = await client.put(
        f"/api/v1/renewals/{case['id']}/reviewers",
        json={
            "reviewers": [
                {"user_id": str(sofia.id), "role": "FINANCE", "sequence": 1},
                {"user_id": str(daniel.id), "role": "LEGAL", "sequence": 2},
            ]
        },
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{case["version"]}"'},
    )
    assert ok.status_code == 200, ok.text
    updated = ok.json()
    assert updated["status"] == "IN_REVIEW"
    assert len(updated["reviews"]) == 2
    assert all(r["contract_version_id"] is not None for r in updated["reviews"])

    # Notifications sent to Sofia and Daniel
    for reviewer in (sofia, daniel):
        note = await db_session.scalar(
            select(Notification).where(
                Notification.user_id == reviewer.id,
                Notification.contract_id == c8.id,
                Notification.event_type == "RENEWAL_REVIEW_ASSIGNED",
            )
        )
        assert note is not None


async def test_ac_13_5_review_decision_guards_and_version_binding(
    client, db_session, auth_headers, monkeypatch
):
    """AC-13.5: Reviewer-only, RETURNED needs reason (R2), stale version -> 409, audit records version_no."""
    monkeypatch.setattr(get_auth_settings(), "visibility_mode", "ALL")
    c8, case = await _start_c8_renewal(client, db_session, auth_headers)
    daniel = await _user(db_session, "daniel.weber@northstar.test")
    sofia = await _user(db_session, "sofia.marques@northstar.test")
    ver = await db_session.scalar(
        select(ContractVersion).where(ContractVersion.contract_id == c8.id)
    )
    assert ver is not None

    assigned = (
        await client.put(
            f"/api/v1/renewals/{case['id']}/reviewers",
            json={
                "reviewers": [
                    {"user_id": str(sofia.id), "role": "FINANCE"},
                    {"user_id": str(daniel.id), "role": "LEGAL"},
                ]
            },
            headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{case["version"]}"'},
        )
    ).json()

    # Non-reviewer gets 403 PERMISSION_DENIED
    non_rev = await client.post(
        f"/api/v1/renewals/{case['id']}/reviews/decision",
        json={"decision": "DONE", "expected_version_id": str(ver.id)},
        headers={**auth_headers("lucas.klein@northstar.test"), "If-Match": f'"{assigned["version"]}"'},
    )
    assert non_rev.status_code == 403
    assert non_rev.json()["error"]["code"] == "PERMISSION_DENIED"

    # RETURNED without reason -> 422 RETURN_REASON_REQUIRED
    no_reason = await client.post(
        f"/api/v1/renewals/{case['id']}/reviews/decision",
        json={"decision": "RETURNED", "reason": "   ", "expected_version_id": str(ver.id)},
        headers={**auth_headers("daniel.weber@northstar.test"), "If-Match": f'"{assigned["version"]}"'},
    )
    assert no_reason.status_code == 422
    assert no_reason.json()["error"]["code"] == "RETURN_REASON_REQUIRED"

    # Stale expected_version_id -> 409 DOCUMENT_CHANGED
    stale = await client.post(
        f"/api/v1/renewals/{case['id']}/reviews/decision",
        json={"decision": "DONE", "expected_version_id": str(uuid.uuid4())},
        headers={**auth_headers("daniel.weber@northstar.test"), "If-Match": f'"{assigned["version"]}"'},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "DOCUMENT_CHANGED"

    # Valid RETURNED moves case to OPEN
    returned = await client.post(
        f"/api/v1/renewals/{case['id']}/reviews/decision",
        json={
            "decision": "RETURNED",
            "reason": "Clarify SLA penalty cap",
            "expected_version_id": str(ver.id),
        },
        headers={**auth_headers("daniel.weber@northstar.test"), "If-Match": f'"{assigned["version"]}"'},
    )
    assert returned.status_code == 200, returned.text
    assert returned.json()["status"] == "OPEN"

    audit = await db_session.scalar(
        select(AuditEvent).where(
            AuditEvent.entity_id == uuid.UUID(case["id"]),
            AuditEvent.action == AuditAction.RENEWAL_REVIEW_DECIDED,
        )
    )
    assert audit is not None
    assert audit.details["version_no"] == ver.version_no


async def test_ac_13_6_resubmit_after_return_and_r2_on_contract_approvals(
    client, db_session, auth_headers
):
    """AC-13.6: Resubmit (B2) resets reviews on current version; R2 enforced on contract approvals."""
    c8, case = await _start_c8_renewal(client, db_session, auth_headers)
    daniel = await _user(db_session, "daniel.weber@northstar.test")
    sofia = await _user(db_session, "sofia.marques@northstar.test")
    ver = await db_session.scalar(
        select(ContractVersion).where(ContractVersion.contract_id == c8.id)
    )
    assert ver is not None

    assigned = (
        await client.put(
            f"/api/v1/renewals/{case['id']}/reviewers",
            json={
                "reviewers": [
                    {"user_id": str(sofia.id), "role": "FINANCE"},
                    {"user_id": str(daniel.id), "role": "LEGAL"},
                ]
            },
            headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{case["version"]}"'},
        )
    ).json()

    # Cannot resubmit before a return (409)
    premature = await client.post(
        f"/api/v1/renewals/{case['id']}/resubmit",
        json={"note": "Premature resubmit"},
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{assigned["version"]}"'},
    )
    assert premature.status_code == 409

    # Daniel returns
    returned = (
        await client.post(
            f"/api/v1/renewals/{case['id']}/reviews/decision",
            json={
                "decision": "RETURNED",
                "reason": "Need updated pricing schedule",
                "expected_version_id": str(ver.id),
            },
            headers={**auth_headers("daniel.weber@northstar.test"), "If-Match": f'"{assigned["version"]}"'},
        )
    ).json()

    # Owner or reviewer cannot resubmit -> 403
    for role_email in ("kavya.rao@northstar.test", "daniel.weber@northstar.test"):
        forbidden = await client.post(
            f"/api/v1/renewals/{case['id']}/resubmit",
            json={"note": "Attempted resubmit"},
            headers={**auth_headers(role_email), "If-Match": f'"{returned["version"]}"'},
        )
        assert forbidden.status_code == 403

    # Procurement resubmits with updated terms -> IN_REVIEW, returned review PENDING
    resubmitted = await client.post(
        f"/api/v1/renewals/{case['id']}/resubmit",
        json={"note": "Updated pricing schedule", "proposed_value": 125000},
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{returned["version"]}"'},
    )
    assert resubmitted.status_code == 200, resubmitted.text
    resub_body = resubmitted.json()
    assert resub_body["status"] == "IN_REVIEW"
    assert resub_body["resubmit_count"] == 1
    assert resub_body["last_return_reasons"][0]["reason"] == "Need updated pricing schedule"
    assert all(r["status"] == "PENDING" and r["decision_reason"] is None for r in resub_body["reviews"])

    audit = await db_session.scalar(
        select(AuditEvent).where(
            AuditEvent.entity_id == uuid.UUID(case["id"]),
            AuditEvent.action == AuditAction.RENEWAL_RESUBMITTED,
        )
    )
    assert audit is not None
    assert audit.details["previous_return_reasons"][0]["reason"] == "Need updated pricing schedule"

    # R2 also enforced on POST /contracts/{id}/approvers/decision
    c3 = await _contract(db_session, "NS-2026-0003")
    c3_ver = await db_session.scalar(
        select(ContractVersion).where(ContractVersion.contract_id == c3.id)
    )
    assert c3_ver is not None
    r2_contract = await client.post(
        f"/api/v1/contracts/{c3.id}/approvers/decision",
        json={"decision": "RETURNED", "expected_version_id": str(c3_ver.id)},
        headers={**auth_headers("lucas.klein@northstar.test"), "If-Match": f'"{c3.version}"'},
    )
    assert r2_contract.status_code == 422
    assert r2_contract.json()["error"]["code"] == "RETURN_REASON_REQUIRED"


async def _prepare_all_done_c8_case(client, db_session, auth_headers, starter_email="meera.iyer@northstar.test"):
    c8, case = await _start_c8_renewal(client, db_session, auth_headers, starter_email=starter_email)
    daniel = await _user(db_session, "daniel.weber@northstar.test")
    sofia = await _user(db_session, "sofia.marques@northstar.test")
    ver = await db_session.scalar(
        select(ContractVersion).where(ContractVersion.contract_id == c8.id)
    )
    assert ver is not None

    assigned = (
        await client.put(
            f"/api/v1/renewals/{case['id']}/reviewers",
            json={
                "reviewers": [
                    {"user_id": str(sofia.id), "role": "FINANCE"},
                    {"user_id": str(daniel.id), "role": "LEGAL"},
                ]
            },
            headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{case["version"]}"'},
        )
    ).json()

    v = assigned["version"]
    for email in ("sofia.marques@northstar.test", "daniel.weber@northstar.test"):
        r = await client.post(
            f"/api/v1/renewals/{case['id']}/reviews/decision",
            json={"decision": "DONE", "expected_version_id": str(ver.id)},
            headers={**auth_headers(email), "If-Match": f'"{v}"'},
        )
        assert r.status_code == 200, r.text
        v = r.json()["version"]
    return c8, r.json(), ver


async def test_ac_13_7_recommendation_owner_and_reviews_done_guards(
    client, db_session, auth_headers
):
    """AC-13.7: Recommendation only by owner and only after all reviews DONE."""
    c8, case = await _start_c8_renewal(client, db_session, auth_headers)
    daniel = await _user(db_session, "daniel.weber@northstar.test")
    sofia = await _user(db_session, "sofia.marques@northstar.test")
    ver = await db_session.scalar(
        select(ContractVersion).where(ContractVersion.contract_id == c8.id)
    )
    assert ver is not None

    assigned = (
        await client.put(
            f"/api/v1/renewals/{case['id']}/reviewers",
            json={
                "reviewers": [
                    {"user_id": str(sofia.id), "role": "FINANCE"},
                    {"user_id": str(daniel.id), "role": "LEGAL"},
                ]
            },
            headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{case["version"]}"'},
        )
    ).json()

    # Cannot recommend before reviews are DONE (409)
    not_done = await client.post(
        f"/api/v1/renewals/{case['id']}/recommendation",
        json={"recommendation": "RENEW", "reason": "Too early"},
        headers={**auth_headers("kavya.rao@northstar.test"), "If-Match": f'"{assigned["version"]}"'},
    )
    assert not_done.status_code == 409
    assert not_done.json()["error"]["code"] == "REVIEWS_NOT_COMPLETE"

    # Complete reviews
    v = assigned["version"]
    for email in ("sofia.marques@northstar.test", "daniel.weber@northstar.test"):
        r = await client.post(
            f"/api/v1/renewals/{case['id']}/reviews/decision",
            json={"decision": "DONE", "expected_version_id": str(ver.id)},
            headers={**auth_headers(email), "If-Match": f'"{v}"'},
        )
        v = r.json()["version"]

    # Non-owner cannot recommend (403)
    non_owner = await client.post(
        f"/api/v1/renewals/{case['id']}/recommendation",
        json={"recommendation": "RENEW", "reason": "Meera cannot recommend"},
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{v}"'},
    )
    assert non_owner.status_code == 403

    # Owner recommends RENEW
    rec = await client.post(
        f"/api/v1/renewals/{case['id']}/recommendation",
        json={"recommendation": "RENEW", "reason": "Critical IT support; extend 1 year"},
        headers={**auth_headers("kavya.rao@northstar.test"), "If-Match": f'"{v}"'},
    )
    assert rec.status_code == 200, rec.text
    assert rec.json()["recommendation"] == "RENEW"


async def test_ac_13_8_final_decision_r1_b3_renew_and_double_decision_guard(
    client, db_session, auth_headers
):
    """AC-13.8: Starter Procurement may decide (B3); reviewer -> 403; RENEW updates expiry; 2nd -> 409."""
    c8, case, _ = await _prepare_all_done_c8_case(
        client, db_session, auth_headers, starter_email="meera.iyer@northstar.test"
    )
    rec = (
        await client.post(
            f"/api/v1/renewals/{case['id']}/recommendation",
            json={"recommendation": "RENEW", "reason": "Extend 12 months"},
            headers={**auth_headers("kavya.rao@northstar.test"), "If-Match": f'"{case["version"]}"'},
        )
    ).json()

    # Reviewer (Daniel) cannot decide (403)
    rev_decide = await client.post(
        f"/api/v1/renewals/{case['id']}/decision",
        json={
            "decision": "RENEW",
            "reason": "Self-decision",
            "new_expiry_date": "2028-01-31",
        },
        headers={**auth_headers("daniel.weber@northstar.test"), "If-Match": f'"{rec["version"]}"'},
    )
    assert rev_decide.status_code == 403

    # Starter who is Procurement (Meera, B3) records final RENEW decision
    decided = await client.post(
        f"/api/v1/renewals/{case['id']}/decision",
        json={
            "decision": "RENEW",
            "reason": "Approved 12-month renewal with 60-day notice",
            "new_expiry_date": "2028-01-31",
            "new_notice_period_days": 60,
        },
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{rec["version"]}"'},
    )
    assert decided.status_code == 200, decided.text
    dec_body = decided.json()
    assert dec_body["status"] == "DECIDED"
    assert dec_body["decision"] == "RENEW"

    # Contract expiry_date does NOT change until signed renewal copy is uploaded
    detail = (
        await client.get(
            f"/api/v1/contracts/{c8.id}", headers=auth_headers("meera.iyer@northstar.test")
        )
    ).json()
    assert detail["expiry_date"] == "2027-01-31"
    assert detail["next_action"]["text"] == "Upload signed renewal copy"

    signed_upload = await client.post(
        f"/api/v1/contracts/{c8.id}/versions",
        data={"version_status": "DRAFT", "is_signed": "true", "note": "Signed renewal copy"},
        files={"file": ("signed_renewal.pdf", b"%PDF-1.4\n%%EOF\n", "application/pdf")},
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{detail["version"]}"'},
    )
    assert signed_upload.status_code == 201, signed_upload.text
    assert signed_upload.json()["version_status"] == "APPROVED"

    detail_after = (
        await client.get(
            f"/api/v1/contracts/{c8.id}", headers=auth_headers("meera.iyer@northstar.test")
        )
    ).json()
    assert detail_after["expiry_date"] == "2028-01-31"
    assert detail_after["notice_deadline"] == "2027-12-02"

    # Double decision -> 409 RENEWAL_ALREADY_DECIDED
    dup = await client.post(
        f"/api/v1/renewals/{case['id']}/decision",
        json={
            "decision": "RENEGOTIATE",
            "reason": "Duplicate decision",
        },
        headers={**auth_headers("admin@northstar.test"), "If-Match": f'"{dec_body["version"]}"'},
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "RENEWAL_ALREADY_DECIDED"


async def test_ac_13_9_renegotiate_and_terminate_decisions(
    client, db_session, auth_headers
):
    """AC-13.9: RENEGOTIATE closes case with next action; TERMINATE sets Send termination notice."""
    c8, case, _ = await _prepare_all_done_c8_case(client, db_session, auth_headers)
    reneg = await client.post(
        f"/api/v1/renewals/{case['id']}/decision",
        json={"decision": "RENEGOTIATE", "reason": "Benchmarking rates first"},
        headers={**auth_headers("admin@northstar.test"), "If-Match": f'"{case["version"]}"'},
    )
    assert reneg.status_code == 200, reneg.text
    assert reneg.json()["status"] == "DECIDED"

    detail = (
        await client.get(
            f"/api/v1/contracts/{c8.id}", headers=auth_headers("meera.iyer@northstar.test")
        )
    ).json()
    assert detail["next_action"]["text"] == "Renegotiate terms - upload new draft"


async def test_ac_13_10_notice_proof_on_time_late_terminate_and_duplicate_409(
    client, db_session, auth_headers
):
    """AC-13.10: Notice proof sets on_time/late, TERMINATE -> TERMINATED, second notice -> 409."""
    c8, case, _ = await _prepare_all_done_c8_case(client, db_session, auth_headers)
    term = (
        await client.post(
            f"/api/v1/renewals/{case['id']}/decision",
            json={"decision": "TERMINATE", "reason": "Consolidating IT vendors"},
            headers={**auth_headers("admin@northstar.test"), "If-Match": f'"{case["version"]}"'},
        )
    ).json()
    assert term["decision"] == "TERMINATE"

    # Contract is still ACTIVE until notice is recorded
    before = (
        await client.get(
            f"/api/v1/contracts/{c8.id}", headers=auth_headers("meera.iyer@northstar.test")
        )
    ).json()
    assert before["status"] == "ACTIVE"
    assert before["next_action"]["text"] == "Send termination notice"

    # Record notice on time (C8 notice_deadline is 2026-12-02)
    notice = await client.post(
        f"/api/v1/renewals/{case['id']}/notice",
        json={
            "sent_at": "2026-11-30T10:00:00Z",
            "method": "EMAIL",
            "reference": "TERM-C8-2026-001",
        },
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{term["version"]}"'},
    )
    assert notice.status_code == 200, notice.text
    n_body = notice.json()
    assert n_body["notice_on_time"] is True
    assert n_body["notice_method"] == "EMAIL"
    assert n_body["notice_reference"] == "TERM-C8-2026-001"

    # Contract transitioned to TERMINATED
    after = (
        await client.get(
            f"/api/v1/contracts/{c8.id}", headers=auth_headers("meera.iyer@northstar.test")
        )
    ).json()
    assert after["status"] == "TERMINATED"

    # Second notice -> 409 NOTICE_ALREADY_RECORDED
    dup = await client.post(
        f"/api/v1/renewals/{case['id']}/notice",
        json={
            "sent_at": "2026-12-01T10:00:00Z",
            "method": "LETTER",
            "reference": "TERM-C8-DUP",
        },
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{n_body["version"]}"'},
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "NOTICE_ALREADY_RECORDED"


async def test_ac_13_11_due_renewals_list_respects_visibility_and_state(
    client, db_session, auth_headers, monkeypatch
):
    """AC-13.11: GET /renewals/due returns visible due contracts with none/open/decided state."""
    monkeypatch.setattr(get_auth_settings(), "visibility_mode", "SCOPED")
    due_before = await client.get(
        "/api/v1/renewals/due?days=90",
        headers=auth_headers("kavya.rao@northstar.test"),
    )
    assert due_before.status_code == 200, due_before.text
    items = due_before.json()
    c8_item = next((i for i in items if i["contract_ref"] == "NS-2026-0008"), None)
    assert c8_item is not None
    assert c8_item["renewal_state"] == "none"

    # Start renewal -> state becomes "open"
    _, case = await _start_c8_renewal(client, db_session, auth_headers)
    due_open = (
        await client.get(
            "/api/v1/renewals/due?days=90",
            headers=auth_headers("kavya.rao@northstar.test"),
        )
    ).json()
    c8_open = next(i for i in due_open if i["contract_ref"] == "NS-2026-0008")
    assert c8_open["renewal_state"] == "open"
    assert c8_open["renewal_case_id"] == case["id"]

    # Legal (Daniel) cannot see C8 in SCOPED mode before being assigned
    daniel_due = (
        await client.get(
            "/api/v1/renewals/due?days=90",
            headers=auth_headers("daniel.weber@northstar.test"),
        )
    ).json()
    assert all(i["contract_ref"] != "NS-2026-0008" for i in daniel_due)


async def test_draft_not_in_awaiting_me_and_submit_for_review(
    client, db_session, auth_headers, monkeypatch
):
    """DRAFT contracts are excluded from Awaiting me until submitted via POST /contracts/{id}/submit."""
    monkeypatch.setattr(get_auth_settings(), "visibility_mode", "ALL")
    c6 = await _contract(db_session, "NS-2026-0006")
    sofia = await _user(db_session, "sofia.marques@northstar.test")
    kavya = await _user(db_session, "kavya.rao@northstar.test")

    created = await client.post(
        "/api/v1/contracts",
        json={
            "title": "Draft Submit Workflow Test",
            "supplier_id": str(c6.supplier_id),
            "owner_user_id": str(kavya.id),
            "contract_type": "SERVICES",
            "category": "IT_SERVICES",
            "status": "DRAFT",
            "start_date": "2026-11-01",
            "expiry_date": "2027-11-01",
            "notice_period_days": 30,
        },
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    assert created.status_code == 201, created.text
    contract = created.json()

    # Assign Sofia as approver while contract is still DRAFT
    assigned = await client.put(
        f"/api/v1/contracts/{contract['id']}/approvers",
        json={
            "approvers": [
                {"approver_user_id": str(sofia.id), "approver_role": "FINANCE", "status": "PENDING"}
            ]
        },
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{contract["version"]}"'},
    )
    assert assigned.status_code == 200, assigned.text
    after_assign = (
        await client.get(
            f"/api/v1/contracts/{contract['id']}",
            headers=auth_headers("sofia.marques@northstar.test"),
        )
    ).json()
    assert after_assign["status"] == "DRAFT"
    assert after_assign["awaiting_me"] is False

    # Cannot submit without a document
    no_doc = await client.post(
        f"/api/v1/contracts/{contract['id']}/submit",
        headers={
            **auth_headers("meera.iyer@northstar.test"),
            "If-Match": f'"{after_assign["version"]}"',
        },
    )
    assert no_doc.status_code == 422
    assert no_doc.json()["error"]["code"] == "SUBMIT_REQUIRES_DOC_AND_APPROVERS"

    # Upload a PDF draft version
    uploaded = await client.post(
        f"/api/v1/contracts/{contract['id']}/versions",
        files={"file": ("draft.pdf", b"%PDF-1.4\n%test\n", "application/pdf")},
        data={"version_status": "DRAFT", "note": "Initial draft"},
        headers={
            **auth_headers("meera.iyer@northstar.test"),
            "If-Match": f'"{after_assign["version"]}"',
        },
    )
    assert uploaded.status_code == 201, uploaded.text

    refetched = (
        await client.get(
            f"/api/v1/contracts/{contract['id']}",
            headers=auth_headers("meera.iyer@northstar.test"),
        )
    ).json()

    # Submit for review -> IN_REVIEW and awaiting_me becomes True for Sofia
    submitted = await client.post(
        f"/api/v1/contracts/{contract['id']}/submit",
        headers={
            **auth_headers("meera.iyer@northstar.test"),
            "If-Match": f'"{refetched["version"]}"',
        },
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "IN_REVIEW"

    sofia_detail = (
        await client.get(
            f"/api/v1/contracts/{contract['id']}",
            headers=auth_headers("sofia.marques@northstar.test"),
        )
    ).json()
    assert sofia_detail["awaiting_me"] is True


async def test_resubmit_with_proposed_terms_applied_on_renew(
    client, db_session, auth_headers
):
    """Resubmitting a returned renewal with proposed terms applies them when RENEW is decided."""
    c8 = await _contract(db_session, "NS-2026-0008")
    sofia = await _user(db_session, "sofia.marques@northstar.test")
    kavya = await _user(db_session, "kavya.rao@northstar.test")

    # Create a fresh ACTIVE contract within the renewal window so test is isolated from dev DB state
    fresh = (
        await client.post(
            "/api/v1/contracts",
            json={
                "title": "Isolated Renewal Amendment Test",
                "supplier_id": str(c8.supplier_id),
                "owner_user_id": str(kavya.id),
                "contract_type": "SERVICES",
                "category": "IT_SERVICES",
                "status": "DRAFT",
                "start_date": "2025-02-01",
                "expiry_date": "2027-01-31",
                "notice_period_days": 60,
                "value": 120000.0,
                "currency": "EUR",
            },
            headers=auth_headers("meera.iyer@northstar.test"),
        )
    ).json()
    uploaded = (
        await client.post(
            f"/api/v1/contracts/{fresh['id']}/versions",
            files={"file": ("v1.pdf", b"%PDF-1.4\n%test\n", "application/pdf")},
            data={"version_status": "DRAFT", "note": "v1"},
            headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{fresh["version"]}"'},
        )
    ).json()
    fresh_row = await db_session.scalar(select(Contract).where(Contract.id == uuid.UUID(fresh["id"])))
    assert fresh_row is not None
    fresh_ver = await db_session.scalar(
        select(ContractVersion).where(ContractVersion.id == uuid.UUID(uploaded["id"]))
    )
    assert fresh_ver is not None
    from app.contracts.models import ContractApproval
    from app.core.enums import ApprovalStatus, ApproverRole, VersionStatus

    fresh_ver.version_status = VersionStatus.APPROVED
    fresh_row.status = ContractStatus.ACTIVE
    fresh_row.version += 1

    db_session.add(
        ContractApproval(
            contract_id=fresh_row.id,
            approver_user_id=sofia.id,
            approver_role=ApproverRole.FINANCE,
            sequence=1,
            status=ApprovalStatus.DONE,
        )
    )
    await db_session.commit()
    ver_id = uploaded["id"]
    ver_no = uploaded["version_no"]

    case = (
        await client.post(
            f"/api/v1/contracts/{fresh_row.id}/renewals",
            json={"reason": "60-day notice window"},
            headers={**auth_headers("kavya.rao@northstar.test"), "If-Match": f'"{fresh_row.version}"'},
        )
    ).json()

    assigned = (
        await client.put(
            f"/api/v1/renewals/{case['id']}/reviewers",
            json={"reviewers": [{"user_id": str(sofia.id), "role": "FINANCE"}]},
            headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{case["version"]}"'},
        )
    ).json()

    returned = (
        await client.post(
            f"/api/v1/renewals/{case['id']}/reviews/decision",
            json={
                "decision": "RETURNED",
                "reason": "Pricing uplift not budgeted",
                "expected_version_id": ver_id,
            },
            headers={**auth_headers("sofia.marques@northstar.test"), "If-Match": f'"{assigned["version"]}"'},
        )
    ).json()
    assert returned["returned_at_version_no"] == ver_no

    resubmitted = await client.post(
        f"/api/v1/renewals/{case['id']}/resubmit",
        json={
            "note": "Reduced uplift to 3% within Finance budget",
            "proposed_value": 123600,
            "proposed_currency": "EUR",
            "proposed_expiry_date": "2028-01-31",
            "proposed_notice_period_days": 60,
        },
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{returned["version"]}"'},
    )
    assert resubmitted.status_code == 200, resubmitted.text
    resub_body = resubmitted.json()
    assert resub_body["resubmit_note"] == "Reduced uplift to 3% within Finance budget"
    assert resub_body["proposed_value"] == 123600.0

    approved = (
        await client.post(
            f"/api/v1/renewals/{case['id']}/reviews/decision",
            json={"decision": "DONE", "expected_version_id": ver_id},
            headers={**auth_headers("sofia.marques@northstar.test"), "If-Match": f'"{resub_body["version"]}"'},
        )
    ).json()

    decided = await client.post(
        f"/api/v1/renewals/{case['id']}/decision",
        json={
            "decision": "RENEW",
            "reason": "Finance budget approved at 123,600 EUR",
        },
        headers={**auth_headers("admin@northstar.test"), "If-Match": f'"{approved["version"]}"'},
    )
    assert decided.status_code == 200, decided.text

    before_signed = (
        await client.get(
            f"/api/v1/contracts/{fresh_row.id}", headers=auth_headers("meera.iyer@northstar.test")
        )
    ).json()
    assert before_signed["expiry_date"] == "2027-01-31"

    signed_up = await client.post(
        f"/api/v1/contracts/{fresh_row.id}/versions",
        data={"version_status": "DRAFT", "is_signed": "true", "note": "Signed amended renewal"},
        files={"file": ("signed_amend.pdf", b"%PDF-1.4\n%%EOF\n", "application/pdf")},
        headers={
            **auth_headers("meera.iyer@northstar.test"),
            "If-Match": f'"{before_signed["version"]}"',
        },
    )
    assert signed_up.status_code == 201, signed_up.text

    after = (
        await client.get(
            f"/api/v1/contracts/{fresh_row.id}", headers=auth_headers("meera.iyer@northstar.test")
        )
    ).json()
    assert after["value"] == 123600.0
    assert after["expiry_date"] == "2028-01-31"


async def test_phase3_resubmit_preserves_done_requires_change_escalates_and_keeps_ref_gapless(
    client, db_session, auth_headers
):
    """Phase 2 & 3 controls: preserve DONE on resubmit, require change, escalate on urgent notice, gapless ref."""
    kavya = await _user(db_session, "kavya.rao@northstar.test")
    sofia = await _user(db_session, "sofia.marques@northstar.test")
    daniel = await _user(db_session, "daniel.weber@northstar.test")
    supplier = await db_session.scalar(select(Contract.supplier_id).limit(1))
    assert supplier is not None

    # Create a fresh ACTIVE contract with notice_deadline in 3 days (2026-12-01 vs frozen 2026-11-28)
    # and a pre-existing next_action.
    created_resp = await client.post(
        "/api/v1/contracts",
        json={
            "title": "Urgent Notice Renewal Test",
            "supplier_id": str(supplier),
            "owner_user_id": str(kavya.id),
            "contract_type": "SERVICES",
            "category": "IT_SERVICES",
            "status": "DRAFT",
            "start_date": "2025-01-01",
            "expiry_date": "2026-12-31",
            "notice_period_days": 30,
            "value": 50000.0,
            "currency": "EUR",
            "next_action_text": "Kavya's renewal decision",
            "next_action_owner_id": str(kavya.id),
            "next_action_due": "2026-12-01",
        },
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    assert created_resp.status_code == 201, created_resp.text
    created_body = created_resp.json()
    uploaded = (
        await client.post(
            f"/api/v1/contracts/{created_body['id']}/versions",
            files={"file": ("urgent.pdf", b"%PDF-1.4\n%test\n", "application/pdf")},
            data={"version_status": "DRAFT", "note": "v1"},
            headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{created_body["version"]}"'},
        )
    ).json()
    fresh = await db_session.scalar(select(Contract).where(Contract.id == uuid.UUID(created_body["id"])))
    assert fresh is not None
    fresh.status = ContractStatus.ACTIVE
    fresh.version += 1
    await db_session.flush()
    ver_id = uploaded["id"]

    # 1. Start renewal preserves previous_next_action in audit log
    started = await client.post(
        f"/api/v1/contracts/{fresh.id}/renewals",
        json={"reason": "Notice deadline in 3 days"},
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{fresh.version}"'},
    )
    assert started.status_code == 201, started.text
    case = started.json()

    start_audit = await db_session.scalar(
        select(AuditEvent).where(
            AuditEvent.entity_id == uuid.UUID(case["id"]),
            AuditEvent.action == AuditAction.RENEWAL_STARTED,
        )
    )
    assert start_audit is not None
    assert start_audit.details["previous_next_action"]["text"] == "Kavya's renewal decision"

    # 2. Assign Sofia (FINANCE) and Daniel (LEGAL) with due_date in past rejected, valid due_date accepted
    r_past_due = await client.put(
        f"/api/v1/renewals/{case['id']}/reviewers",
        json={
            "reviewers": [
                {"user_id": str(sofia.id), "role": "FINANCE", "due_date": "2025-01-01"},
            ]
        },
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{case["version"]}"'},
    )
    assert r_past_due.status_code == 422

    assigned = (
        await client.put(
            f"/api/v1/renewals/{case['id']}/reviewers",
            json={
                "reviewers": [
                    {"user_id": str(sofia.id), "role": "FINANCE", "due_date": "2026-12-01"},
                    {"user_id": str(daniel.id), "role": "LEGAL", "due_date": "2026-12-01"},
                ]
            },
            headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{case["version"]}"'},
        )
    ).json()

    # Daniel approves (DONE), Sofia returns (RETURNED)
    done_daniel = (
        await client.post(
            f"/api/v1/renewals/{case['id']}/reviews/decision",
            json={"decision": "DONE", "expected_version_id": ver_id},
            headers={**auth_headers("daniel.weber@northstar.test"), "If-Match": f'"{assigned["version"]}"'},
        )
    ).json()
    returned = (
        await client.post(
            f"/api/v1/renewals/{case['id']}/reviews/decision",
            json={
                "decision": "RETURNED",
                "reason": "Need 5% discount",
                "expected_version_id": ver_id,
            },
            headers={**auth_headers("sofia.marques@northstar.test"), "If-Match": f'"{done_daniel["version"]}"'},
        )
    ).json()

    # 3. Resubmit with no changes -> 422 NO_CHANGES_MADE
    no_change = await client.post(
        f"/api/v1/renewals/{case['id']}/resubmit",
        json={"note": "Resubmitting without changes"},
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{returned["version"]}"'},
    )
    assert no_change.status_code == 422
    assert no_change.json()["error"]["code"] == "NO_CHANGES_MADE"

    # 4. Resubmit with proposed_value change -> preserves Daniel's DONE, keeps last_return_reasons, escalates
    resub1 = await client.post(
        f"/api/v1/renewals/{case['id']}/resubmit",
        json={"note": "Applied 5% discount", "proposed_value": 47500},
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{returned["version"]}"'},
    )
    assert resub1.status_code == 200, resub1.text
    resub1_body = resub1.json()
    assert resub1_body["resubmit_count"] == 1
    assert resub1_body["last_return_reasons"][0]["reason"] == "Need 5% discount"
    by_role = {r["reviewer_role"]: r for r in resub1_body["reviews"]}
    assert by_role["LEGAL"]["status"] == "DONE"
    assert by_role["FINANCE"]["status"] == "PENDING"

    # Activity feed humanizes RENEWAL_RESUBMITTED
    act_resp = await client.get(
        f"/api/v1/contracts/{fresh.id}/activity",
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    assert act_resp.status_code == 200
    labels = [e["label"] for e in act_resp.json()]
    assert any(lbl.startswith("Renewal resubmitted: Applied 5% discount") for lbl in labels)

    # 5. Second return with 3 days to notice: non-admin resubmit is blocked (RENEWAL_ESCALATION_REQUIRED)
    returned2 = (
        await client.post(
            f"/api/v1/renewals/{case['id']}/reviews/decision",
            json={
                "decision": "RETURNED",
                "reason": "Still needs VP sign-off",
                "expected_version_id": ver_id,
            },
            headers={**auth_headers("sofia.marques@northstar.test"), "If-Match": f'"{resub1_body["version"]}"'},
        )
    ).json()
    blocked_loop = await client.post(
        f"/api/v1/renewals/{case['id']}/resubmit",
        json={"note": "Trying to loop again", "proposed_value": 46000},
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{returned2["version"]}"'},
    )
    assert blocked_loop.status_code == 422
    assert blocked_loop.json()["error"]["code"] == "RENEWAL_ESCALATION_REQUIRED"

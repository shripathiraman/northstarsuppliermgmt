"""Tests for US-13 / CC-04: contract renewal workflow (T1-T4)."""

import uuid

from sqlalchemy import select

from app.auth.config import get_auth_settings
from app.contracts.models import Contract
from app.core.audit import AuditEvent
from app.core.enums import AuditAction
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

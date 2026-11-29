"""Tests for US-12 / CC-03: in-app notifications and simulated email log."""

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.contracts.models import Contract
from app.notifications.models import EmailLog, Notification
from app.users.models import User


async def _user(db_session, email: str) -> User:
    user = await db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    return user


async def test_ac_12_3_dedupe_key_unique_per_user(db_session):
    """AC-12.3 (T0): (user_id, dedupe_key) is unique in notifications and email_log."""
    meera = await _user(db_session, "meera.iyer@northstar.test")

    db_session.add(
        Notification(user_id=meera.id, event_type="ESCALATION", title="t", body="b", dedupe_key="k1")
    )
    db_session.add(
        EmailLog(
            to_user_id=meera.id,
            to_email=meera.email,
            subject="s",
            body_preview="b",
            event_type="ESCALATION",
            dedupe_key="k1",
        )
    )
    await db_session.flush()
    stored = await db_session.scalar(select(Notification).where(Notification.dedupe_key == "k1"))
    assert stored.version == 1 and stored.read_at is None
    email = await db_session.scalar(select(EmailLog).where(EmailLog.dedupe_key == "k1"))
    assert email.status == "SIMULATED"

    nested = await db_session.begin_nested()
    db_session.add(
        Notification(user_id=meera.id, event_type="ESCALATION", title="t", body="b", dedupe_key="k1")
    )
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await nested.rollback()


async def _contract(db_session, ref: str) -> Contract:
    contract = await db_session.scalar(select(Contract).where(Contract.contract_ref == ref))
    assert contract is not None
    return contract


async def _notifications_for(db_session, user: User, event_type: str | None = None):
    stmt = select(Notification).where(Notification.user_id == user.id)
    if event_type:
        stmt = stmt.where(Notification.event_type == event_type)
    return list((await db_session.scalars(stmt)).all())


async def _emails_for(db_session, user: User, event_type: str | None = None):
    stmt = select(EmailLog).where(EmailLog.to_user_id == user.id)
    if event_type:
        stmt = stmt.where(EmailLog.event_type == event_type)
    return list((await db_session.scalars(stmt)).all())


async def test_ac_12_1_assigning_pending_approver_notifies_and_logs_email(
    client, db_session, auth_headers
):
    """AC-12.1: A newly assigned PENDING approver gets an in-app notification and a SIMULATED email."""
    c3 = await _contract(db_session, "NS-2026-0003")
    meera = await _user(db_session, "meera.iyer@northstar.test")
    lucas = await _user(db_session, "lucas.klein@northstar.test")
    sofia = await _user(db_session, "sofia.marques@northstar.test")

    body = {
        "approvers": [
            {"approver_user_id": str(meera.id), "approver_role": "PROCUREMENT", "status": "PENDING"},
            {"approver_user_id": str(lucas.id), "approver_role": "SECURITY", "status": "PENDING"},
            {"approver_user_id": str(sofia.id), "approver_role": "FINANCE", "status": "PENDING"},
        ]
    }
    headers = {**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{c3.version}"'}
    resp = await client.put(f"/api/v1/contracts/{c3.id}/approvers", json=body, headers=headers)
    assert resp.status_code == 200, resp.text

    sofia_notes = await _notifications_for(db_session, sofia, "APPROVAL_ASSIGNED")
    assert len(sofia_notes) == 1
    assert sofia_notes[0].contract_id == c3.id
    assert "NS-2026-0003" in sofia_notes[0].title
    sofia_emails = await _emails_for(db_session, sofia, "APPROVAL_ASSIGNED")
    assert len(sofia_emails) == 1
    assert sofia_emails[0].status == "SIMULATED"
    assert sofia_emails[0].to_email == sofia.email
    # Approvers already on the contract are not re-notified.
    assert await _notifications_for(db_session, lucas, "APPROVAL_ASSIGNED") == []


async def test_ac_12_2_returning_contract_notifies_owner_and_logs_email(
    client, db_session, auth_headers
):
    """AC-12.2: A RETURNED decision notifies the contract owner in-app and by simulated email."""
    c3 = await _contract(db_session, "NS-2026-0003")
    kavya = await _user(db_session, "kavya.rao@northstar.test")  # C3 owner

    headers = {**auth_headers("lucas.klein@northstar.test"), "If-Match": f'"{c3.version}"'}
    resp = await client.post(
        f"/api/v1/contracts/{c3.id}/approvers/decision",
        json={"decision": "RETURNED", "note": "Security terms missing"},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text

    notes = await _notifications_for(db_session, kavya, "CONTRACT_RETURNED")
    assert len(notes) == 1
    assert notes[0].contract_id == c3.id
    assert "Security terms missing" in notes[0].body
    emails = await _emails_for(db_session, kavya, "CONTRACT_RETURNED")
    assert len(emails) == 1 and emails[0].status == "SIMULATED"

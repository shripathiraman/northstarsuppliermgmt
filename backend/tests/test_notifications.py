"""Tests for US-12 / CC-03: in-app notifications and simulated email log."""

from datetime import date

import pytest
from freezegun import freeze_time
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.contracts.models import Contract
from app.notifications import service as notification_service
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


async def test_ac_12_3_milestone_reminders_fire_once_per_threshold(db_session):
    """AC-12.3: 90/60/30 reminders go to owner + next-action owner once; a re-run adds nothing."""
    admin = await _user(db_session, "admin@northstar.test")
    tom = await _user(db_session, "tom.becker@northstar.test")  # C2 owner (19 days to notice)
    meera = await _user(db_session, "meera.iyer@northstar.test")  # C2 next-action owner
    kavya = await _user(db_session, "kavya.rao@northstar.test")  # C1 (63d), C3 (84d), C4 (38d)

    first = await notification_service.run_reminders(db_session, admin)
    await db_session.flush()

    assert first["run_date"] == date(2026, 11, 28)
    assert first["is_monday"] is False
    assert first["escalation_notifications"] == 0

    tom_30 = await _notifications_for(db_session, tom, "NOTICE_REMINDER_30")
    assert [n.dedupe_key.split(":")[0] for n in tom_30] == ["NOTICE_REMINDER_30"]
    # Only the tightest crossed threshold fires (no 60/90 burst for a 19-day contract).
    assert await _notifications_for(db_session, tom, "NOTICE_REMINDER_90") == []
    assert len(await _notifications_for(db_session, meera, "NOTICE_REMINDER_30")) == 1
    assert len(await _emails_for(db_session, meera, "NOTICE_REMINDER_30")) == 1
    assert len(await _notifications_for(db_session, kavya, "NOTICE_REMINDER_90")) == 2  # C1, C3
    assert len(await _notifications_for(db_session, kavya, "NOTICE_REMINDER_60")) == 1  # C4
    assert first["milestone_notifications"] > 0

    second = await notification_service.run_reminders(db_session, admin)
    await db_session.flush()
    assert second["milestone_notifications"] == 0
    assert second["emails_logged"] == 0
    assert second["duplicates_skipped"] == first["milestone_notifications"]
    assert len(await _notifications_for(db_session, tom, "NOTICE_REMINDER_30")) == 1

    # Expired contracts (C6) never get reminders.
    c6 = await _contract(db_session, "NS-2026-0006")
    c6_notes = await db_session.scalars(select(Notification).where(Notification.contract_id == c6.id))
    assert list(c6_notes) == []


async def test_ac_12_4_monday_escalation_to_procurement_and_admin_weekly(db_session):
    """AC-12.4: On Mondays At-risk / overdue contracts escalate to Procurement & Admin once per ISO week."""
    admin = await _user(db_session, "admin@northstar.test")
    meera = await _user(db_session, "meera.iyer@northstar.test")
    tom = await _user(db_session, "tom.becker@northstar.test")
    c2 = await _contract(db_session, "NS-2026-0002")

    with freeze_time("2026-11-30 09:00:00+00:00"):  # Monday, ISO week 49
        result = await notification_service.run_reminders(db_session, admin)
        await db_session.flush()
        assert result["is_monday"] is True
        assert result["escalation_notifications"] >= 2

        again = await notification_service.run_reminders(db_session, admin)
        await db_session.flush()
        assert again["escalation_notifications"] == 0

    for user in (meera, admin):
        notes = await _notifications_for(db_session, user, "ESCALATION")
        assert [n.contract_id for n in notes] == [c2.id]
        assert notes[0].dedupe_key == f"ESCALATION:{c2.id}:2026-W49"
        assert len(await _emails_for(db_session, user, "ESCALATION")) == 1
    # Business owners are not escalation recipients.
    assert await _notifications_for(db_session, tom, "ESCALATION") == []

    with freeze_time("2026-12-07 09:00:00+00:00"):  # next Monday: escalates again
        await notification_service.run_reminders(db_session, admin)
        await db_session.flush()
    meera_notes = [
        n for n in await _notifications_for(db_session, meera, "ESCALATION") if n.contract_id == c2.id
    ]
    assert len(meera_notes) == 2  # (C4 also becomes At risk on 12-07; it is escalated separately)
    newest = max(meera_notes, key=lambda n: n.dedupe_key)
    assert newest.dedupe_key.endswith("2026-W50")
    assert "overdue review" in newest.body  # Meera's C2 review was due 2026-12-03


async def test_ac_12_6_escalation_respects_confidential_visibility(db_session):
    """AC-12.6: A confidential At-risk contract escalates to Admin but not to unassigned Procurement."""
    admin = await _user(db_session, "admin@northstar.test")
    meera = await _user(db_session, "meera.iyer@northstar.test")
    c7 = await _contract(db_session, "NS-2026-0007")
    c7.expiry_date = date(2027, 1, 10)  # notice deadline 2026-10-12 -> overdue notice, At risk
    await db_session.flush()

    with freeze_time("2026-11-30 09:00:00+00:00"):
        await notification_service.run_reminders(db_session, admin)
        await db_session.flush()

    admin_c7 = await db_session.scalars(
        select(Notification).where(
            Notification.user_id == admin.id,
            Notification.contract_id == c7.id,
            Notification.event_type == "ESCALATION",
        )
    )
    assert len(list(admin_c7)) == 1
    meera_c7 = await db_session.scalars(
        select(EmailLog).where(EmailLog.to_user_id == meera.id, EmailLog.contract_id == c7.id)
    )
    assert list(meera_c7) == []

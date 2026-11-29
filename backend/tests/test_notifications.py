"""Tests for US-12 / CC-03: in-app notifications and simulated email log."""

import uuid
from datetime import date

import pytest
from freezegun import freeze_time
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.contracts.models import Contract
from app.core.audit import AuditEvent
from app.core.enums import AuditAction
from app.notifications import service as notification_service
from app.notifications.models import EmailLog, Notification
from app.users.models import User

SEED_MILESTONE_RECIPIENTS = 9  # on 2026-11-28 (includes C8 Kavya NOTICE_REMINDER_30), see test_ac_12_3


async def _fresh_notification(db_session, user: User, contract: Contract | None = None) -> None:
    """Create an unread notification with a unique key so tests never depend on existing rows."""
    await notification_service.notify(
        db_session,
        user,
        contract=contract,
        event_type="ESCALATION",
        title=f"Test notification {uuid.uuid4().hex[:8]}",
        body="Created by a test.",
        dedupe_key=f"test:{uuid.uuid4()}",
    )
    await db_session.flush()


async def _audit_count(db_session, action: AuditAction, actor: User) -> int:
    rows = await db_session.scalars(
        select(AuditEvent.id).where(AuditEvent.action == action, AuditEvent.actor_user_id == actor.id)
    )
    return len(list(rows))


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
    """AC-12.1 / CC-06: Submitting a ReviewCycle notifies ONLY step 1 reviewer and logs a SIMULATED email."""
    from app.reviews.models import ReviewCycle

    c3 = await _contract(db_session, "NS-2026-0003")
    lucas = await _user(db_session, "lucas.klein@northstar.test")
    daniel = await _user(db_session, "daniel.weber@northstar.test")
    sofia = await _user(db_session, "sofia.marques@northstar.test")
    cycle = await db_session.scalar(
        select(ReviewCycle)
        .options(selectinload(ReviewCycle.steps))
        .where(ReviewCycle.contract_id == c3.id)
    )
    assert cycle is not None
    # Reset cycle to OPEN to exercise submit notification on step 1
    from app.core.enums import ReviewCycleStatus

    cycle.status = ReviewCycleStatus.OPEN
    for s in cycle.steps:
        await db_session.delete(s)
    await db_session.flush()

    meera_hdr = auth_headers("meera.iyer@northstar.test")
    r_steps = await client.put(
        f"/api/v1/review-cycles/{cycle.id}/steps",
        json={
            "steps": [
                {"reviewer_user_id": str(daniel.id), "role": "LEGAL", "sequence": 1, "due_date": "2027-01-10"},
                {"reviewer_user_id": str(lucas.id), "role": "SECURITY", "sequence": 2, "due_date": "2027-01-15"},
                {"reviewer_user_id": str(sofia.id), "role": "FINANCE", "sequence": 3, "due_date": "2027-01-20"},
            ]
        },
        headers={**meera_hdr, "If-Match": f'"{cycle.version}"'},
    )
    assert r_steps.status_code == 200, r_steps.text
    r_sub = await client.post(
        f"/api/v1/review-cycles/{cycle.id}/submit",
        headers={**meera_hdr, "If-Match": r_steps.headers["ETag"]},
    )
    assert r_sub.status_code == 200, r_sub.text

    daniel_notes = await _notifications_for(db_session, daniel, "REVIEW_CYCLE_SUBMITTED")
    assert len(daniel_notes) == 1
    assert daniel_notes[0].contract_id == c3.id
    daniel_emails = await _emails_for(db_session, daniel, "REVIEW_CYCLE_SUBMITTED")
    assert len(daniel_emails) == 1
    assert daniel_emails[0].status == "SIMULATED"
    # Step 2 (Lucas, PENDING) is NOT notified until step 1 approves (sequential!).
    assert await _notifications_for(db_session, lucas, "REVIEW_CYCLE_SUBMITTED") == []


async def test_ac_12_2_returning_contract_notifies_owner_and_logs_email(
    client, db_session, auth_headers
):
    """AC-12.2 / CC-06: A RETURN decision notifies contract owner in-app and by simulated email."""
    from app.reviews.models import ReviewCycle

    c3 = await _contract(db_session, "NS-2026-0003")
    kavya = await _user(db_session, "kavya.rao@northstar.test")  # C3 owner
    cycle = await db_session.scalar(
        select(ReviewCycle)
        .options(selectinload(ReviewCycle.steps))
        .where(ReviewCycle.contract_id == c3.id)
    )
    assert cycle is not None
    step1 = next(s for s in cycle.steps if s.sequence == 1)  # Meera is IN_REVIEW step 1 on C3

    headers = {**auth_headers("meera.iyer@northstar.test"), "If-Match": f'"{cycle.version}"'}
    resp = await client.post(
        f"/api/v1/review-cycles/{cycle.id}/steps/{step1.id}/decision",
        json={
            "decision": "RETURN",
            "decision_category": "SECURITY_COMPLIANCE",
            "decision_reason": "Security terms missing",
        },
        headers=headers,
    )
    assert resp.status_code == 200, resp.text

    notes = await _notifications_for(db_session, kavya, "REVIEW_STEP_DECIDED")
    assert len(notes) == 1
    assert notes[0].contract_id == c3.id
    assert "Security terms missing" in notes[0].body
    emails = await _emails_for(db_session, kavya, "REVIEW_STEP_DECIDED")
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
    # 8 recipients: C1 Kavya+Sofia, C2 Tom+Meera, C3 Kavya+Lucas, C4 Kavya+Sofia. Rows may already exist
    # in a dev database where someone ran reminders, so count created + already-present.
    assert first["milestone_notifications"] + first["duplicates_skipped"] == SEED_MILESTONE_RECIPIENTS

    second = await notification_service.run_reminders(db_session, admin)
    await db_session.flush()
    assert second["milestone_notifications"] == 0
    assert second["emails_logged"] == 0
    assert second["duplicates_skipped"] == SEED_MILESTONE_RECIPIENTS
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
    c8 = await _contract(db_session, "NS-2026-0008")

    with freeze_time("2026-11-30 09:00:00+00:00"):  # Monday, ISO week 49
        result = await notification_service.run_reminders(db_session, admin)
        await db_session.flush()
        assert result["is_monday"] is True

        again = await notification_service.run_reminders(db_session, admin)
        await db_session.flush()
        assert again["escalation_notifications"] == 0

    for user in (meera, admin):
        notes = await _notifications_for(db_session, user, "ESCALATION")
        assert {n.contract_id for n in notes} == {c2.id, c8.id}
        c2_note = next(n for n in notes if n.contract_id == c2.id)
        assert c2_note.dedupe_key == f"ESCALATION:{c2.id}:2026-W49"
        assert len(await _emails_for(db_session, user, "ESCALATION")) == 2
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


# ---------------------------------------------------------------- API (T3)


async def _run_reminders_as_admin(client, auth_headers):
    resp = await client.post(
        "/api/v1/notifications/run-reminders", headers=auth_headers("admin@northstar.test")
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


async def test_ac_12_3_run_reminders_endpoint_is_idempotent_and_audited(
    client, db_session, auth_headers
):
    """AC-12.3: POST run-reminders (Procurement/Admin) returns a summary, dedupes, and is audited."""
    meera = await _user(db_session, "meera.iyer@northstar.test")
    hdr = auth_headers("meera.iyer@northstar.test")
    runs_before = await _audit_count(db_session, AuditAction.REMINDERS_RUN, meera)

    first = await client.post("/api/v1/notifications/run-reminders", headers=hdr)
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["run_date"] == "2026-11-28"
    assert body["is_monday"] is False
    assert body["milestone_notifications"] + body["duplicates_skipped"] == SEED_MILESTONE_RECIPIENTS

    second = await client.post("/api/v1/notifications/run-reminders", headers=hdr)
    assert second.status_code == 200
    assert second.json()["milestone_notifications"] == 0
    assert second.json()["emails_logged"] == 0

    assert await _audit_count(db_session, AuditAction.REMINDERS_RUN, meera) == runs_before + 2


async def test_ac_12_9_run_reminders_forbidden_for_business_owner(client, db_session, auth_headers):
    """AC-12.9 (S): Non Procurement/Admin roles get 403 and a PERMISSION_DENIED audit event."""
    kavya = await _user(db_session, "kavya.rao@northstar.test")
    denied_before = await _audit_count(db_session, AuditAction.PERMISSION_DENIED, kavya)
    resp = await client.post(
        "/api/v1/notifications/run-reminders", headers=auth_headers("kavya.rao@northstar.test")
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"
    assert await _audit_count(db_session, AuditAction.PERMISSION_DENIED, kavya) == denied_before + 1


async def test_ac_12_5_mark_read_requires_if_match_and_bumps_version(
    client, db_session, auth_headers
):
    """AC-12.5: mark-read needs If-Match (428 missing, 409 stale) and increments version."""
    tom_hdr = auth_headers("tom.becker@northstar.test")
    tom = await _user(db_session, "tom.becker@northstar.test")
    await _fresh_notification(db_session, tom, await _contract(db_session, "NS-2026-0002"))

    listing = await client.get("/api/v1/notifications", headers=tom_hdr)
    assert listing.status_code == 200, listing.text
    data = listing.json()
    assert data["unread_count"] >= 1
    item = data["items"][0]  # newest first: the one just created
    assert item["read_at"] is None and item["version"] == 1
    assert item["contract_ref"] == "NS-2026-0002"

    url = f"/api/v1/notifications/{item['id']}/read"
    missing = await client.post(url, headers=tom_hdr)
    assert missing.status_code == 428
    assert missing.json()["error"]["code"] == "IF_MATCH_REQUIRED"

    stale = await client.post(url, headers={**tom_hdr, "If-Match": '"7"'})
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "STALE_NOTIFICATION_VERSION"

    ok = await client.post(url, headers={**tom_hdr, "If-Match": '"1"'})
    assert ok.status_code == 200, ok.text
    assert ok.json()["version"] == 2 and ok.json()["read_at"] is not None
    assert ok.headers["ETag"] == '"2"'

    after = (await client.get("/api/v1/notifications", headers=tom_hdr)).json()
    assert after["unread_count"] == data["unread_count"] - 1

    reads = await db_session.scalars(
        select(AuditEvent).where(
            AuditEvent.action == AuditAction.NOTIFICATION_READ,
            AuditEvent.entity_id == uuid.UUID(item["id"]),
        )
    )
    assert len(list(reads)) == 1


async def test_ac_12_5_read_all_marks_every_unread_notification(client, db_session, auth_headers):
    """AC-12.5: read-all marks all visible unread notifications read and reports the count."""
    kavya_hdr = auth_headers("kavya.rao@northstar.test")
    kavya = await _user(db_session, "kavya.rao@northstar.test")
    await _run_reminders_as_admin(client, auth_headers)
    await _fresh_notification(db_session, kavya)
    await _fresh_notification(db_session, kavya)
    before = (await client.get("/api/v1/notifications", headers=kavya_hdr)).json()
    assert before["unread_count"] >= 2

    resp = await client.post("/api/v1/notifications/read-all", headers=kavya_hdr)
    assert resp.status_code == 200, resp.text
    assert resp.json()["updated"] == before["unread_count"]

    after = (await client.get("/api/v1/notifications", headers=kavya_hdr)).json()
    assert after["unread_count"] == 0
    assert all(i["read_at"] is not None and i["version"] >= 2 for i in after["items"])
    unread_only = await client.get("/api/v1/notifications?unread_only=true", headers=kavya_hdr)
    assert unread_only.json()["items"] == []


async def test_ac_12_6_cannot_read_other_users_notification(client, db_session, auth_headers):
    """AC-12.6: another user's notification is 404 NOTIFICATION_NOT_FOUND and audited."""
    tom = await _user(db_session, "tom.becker@northstar.test")
    await _fresh_notification(db_session, tom)
    tom_item = (
        await client.get("/api/v1/notifications", headers=auth_headers("tom.becker@northstar.test"))
    ).json()["items"][0]
    sofia = await _user(db_session, "sofia.marques@northstar.test")
    denied_before = await _audit_count(db_session, AuditAction.PERMISSION_DENIED, sofia)

    resp = await client.post(
        f"/api/v1/notifications/{tom_item['id']}/read",
        headers={**auth_headers("sofia.marques@northstar.test"), "If-Match": '"1"'},
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOTIFICATION_NOT_FOUND"
    assert await _audit_count(db_session, AuditAction.PERMISSION_DENIED, sofia) == denied_before + 1


async def test_ac_12_6_notifications_hidden_when_contract_not_visible(
    client, db_session, auth_headers
):
    """AC-12.6: notifications/emails about a confidential contract the user cannot see are hidden."""
    meera = await _user(db_session, "meera.iyer@northstar.test")
    c7 = await _contract(db_session, "NS-2026-0007")  # confidential; Meera not assigned
    await notification_service.notify(
        db_session,
        meera,
        contract=c7,
        event_type="ESCALATION",
        title="Escalation: NS-2026-0007",
        body="secret",
        dedupe_key="test-hidden",
    )
    await db_session.flush()

    hdr = auth_headers("meera.iyer@northstar.test")
    notes = (await client.get("/api/v1/notifications", headers=hdr)).json()
    assert all(i["contract_id"] != str(c7.id) for i in notes["items"])
    emails = (await client.get("/api/v1/email-log", headers=hdr)).json()
    assert all(e["contract_id"] != str(c7.id) for e in emails["items"])

    admin_emails = (
        await client.get("/api/v1/email-log?size=100", headers=auth_headers("admin@northstar.test"))
    ).json()
    assert any(e["contract_id"] == str(c7.id) for e in admin_emails["items"])


async def test_ac_16_28_step_due_soon_reminder_2_days_before(db_session):
    """AC-16.28 / AC-16.29: 2-day pre-due reminder fires once per active/pending step+due_date and dedupes."""
    from app.reviews.models import ReviewCycle

    admin = await _user(db_session, "admin@northstar.test")
    daniel = await _user(db_session, "daniel.weber@northstar.test")
    c2 = await _contract(db_session, "NS-2026-0002")  # due_date on seed C2: step 1 2026-12-03, step 2 2026-12-08
    cycle = await db_session.scalar(
        select(ReviewCycle)
        .options(selectinload(ReviewCycle.steps))
        .where(ReviewCycle.contract_id == c2.id)
    )
    assert cycle is not None
    step2 = next(s for s in cycle.steps if s.sequence == 2)
    step2.due_date = date(2026, 12, 8)
    await db_session.flush()

    # Freeze to 2026-12-06 (2 days before 2026-12-08)
    with freeze_time("2026-12-06 09:00:00+00:00"):
        await notification_service.run_reminders(db_session, admin)
        await db_session.flush()
        # Run a second time -> deduplicated
        await notification_service.run_reminders(db_session, admin)
        await db_session.flush()

    notes = await _notifications_for(db_session, daniel, "REVIEW_DUE_SOON")
    c2_notes = [n for n in notes if n.contract_id == c2.id]
    assert len(c2_notes) == 1
    assert c2_notes[0].dedupe_key == f"REVIEW_DUE_SOON:{step2.id}:2026-12-08"


async def test_ac_16_30_review_escalation_on_overdue_step_and_14d_notice(db_session):
    """AC-16.30 / AC-16.31 / AC-16.32: Escalation fires to owner + Procurement on overdue step OR <=14d notice when cycle open."""
    admin = await _user(db_session, "admin@northstar.test")
    tom = await _user(db_session, "tom.becker@northstar.test")  # C2 owner (notice_deadline = 2026-12-17)
    meera = await _user(db_session, "meera.iyer@northstar.test")  # PROCUREMENT
    c2 = await _contract(db_session, "NS-2026-0002")

    # On 2026-12-04: C2 step 1 due 2026-12-03 is overdue AND notice_deadline (2026-12-17) is 13 days away (<=14)
    with freeze_time("2026-12-04 09:00:00+00:00"):
        await notification_service.run_reminders(db_session, admin)
        await db_session.flush()

    for recipient in (tom, meera):
        esc = [
            n
            for n in await _notifications_for(db_session, recipient, "REVIEW_ESCALATED")
            if n.contract_id == c2.id
        ]
        assert len(esc) == 1
        assert "overdue" in esc[0].body or "notice deadline" in esc[0].body

    # C5 has closed (APPROVED) cycle -> no REVIEW_ESCALATED even if near deadline
    c5 = await _contract(db_session, "NS-2026-0005")
    c5_esc = list(
        (
            await db_session.scalars(
                select(Notification).where(
                    Notification.contract_id == c5.id,
                    Notification.event_type == "REVIEW_ESCALATED",
                )
            )
        ).all()
    )
    assert c5_esc == []


async def test_ac_12_6_email_log_admin_sees_all_non_admin_sees_own(client, db_session, auth_headers):
    """AC-12.6: Admin sees all visible email log rows; non-admin only rows addressed to them."""
    tom = await _user(db_session, "tom.becker@northstar.test")
    await _run_reminders_as_admin(client, auth_headers)

    own = await client.get("/api/v1/email-log", headers=auth_headers("tom.becker@northstar.test"))
    assert own.status_code == 200, own.text
    own_body = own.json()
    assert own_body["total"] >= 1
    assert {e["to_user_id"] for e in own_body["items"]} == {str(tom.id)}
    first = own_body["items"][0]
    assert first["status"] == "SIMULATED"
    assert set(first) >= {
        "id", "to_user_id", "to_email", "subject", "body_preview", "contract_id",
        "event_type", "status", "dedupe_key", "created_at",
    }

    everyone = (
        await client.get("/api/v1/email-log?size=100", headers=auth_headers("admin@northstar.test"))
    ).json()
    assert everyone["total"] > own_body["total"]
    assert len({e["to_user_id"] for e in everyone["items"]}) > 1


async def test_ac_12_6_notifications_require_authentication(client):
    """AC-12.6 (S): anonymous calls are rejected with 401."""
    assert (await client.get("/api/v1/notifications")).status_code == 401
    assert (await client.get("/api/v1/email-log")).status_code == 401

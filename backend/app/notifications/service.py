"""Notification business rules: domain-event notifications and the simulated email channel.

Every notification is written twice behind one call: an in-app row (real) and a SIMULATED
email_log row (Q81 - no SMTP in V1). Both are deduplicated by (recipient, dedupe_key).
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import func, not_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.contracts.buckets import business_today, sql_days_to_notice, sql_is_expired
from app.contracts.models import Contract
from app.contracts.repository import visibility_predicate
from app.core.audit import record_audit_event, record_permission_denied
from app.core.concurrency import check_expected_version
from app.core.enums import (
    COMPLIANCE_DOC_TYPES,
    AuditAction,
    DocumentOwnerType,
    DocumentStatus,
    ReviewCycleStatus,
    ReviewStepStatus,
    UserRole,
)
from app.core.exceptions import AppError
from app.documents.models import Document
from app.notifications import repository
from app.notifications.models import Notification
from app.reviews.config import get_review_settings
from app.reviews.models import ReviewCycle, ReviewRoundEvent, ReviewStep
from app.suppliers.models import Supplier
from app.users.models import User

MILESTONE_THRESHOLDS = (30, 60, 90)  # checked tightest first (D2, Option A)
AT_RISK_DAYS = 30
ESCALATION_ROLES = (UserRole.PROCUREMENT, UserRole.ADMIN)

EMAIL_SUBJECT_PREFIX = "[Northstar] "
BODY_PREVIEW_LIMIT = 500


@dataclass
class NotifyResult:
    notification_created: bool
    email_logged: bool


async def notify(
    db: AsyncSession,
    recipient: User,
    *,
    contract: Contract | None,
    event_type: str,
    title: str,
    body: str,
    dedupe_key: str,
) -> NotifyResult:
    """Create the in-app notification and the simulated email for one recipient (deduplicated)."""
    contract_id = contract.id if contract is not None else None
    created = await repository.insert_notification(
        db,
        user_id=recipient.id,
        contract_id=contract_id,
        event_type=event_type,
        title=title,
        body=body,
        dedupe_key=dedupe_key,
    )
    logged = await repository.insert_email_log(
        db,
        to_user_id=recipient.id,
        to_email=recipient.email,
        subject=(EMAIL_SUBJECT_PREFIX + title)[:200],
        body_preview=body[:BODY_PREVIEW_LIMIT],
        contract_id=contract_id,
        event_type=event_type,
        dedupe_key=dedupe_key,
    )
    return NotifyResult(created, logged)


async def _active_users(db: AsyncSession, user_ids: Iterable) -> dict:
    ids = {uid for uid in user_ids if uid is not None}
    if not ids:
        return {}
    users = (await db.scalars(select(User).where(User.id.in_(ids), User.active.is_(True)))).all()
    return {u.id: u for u in users}


async def mark_read(
    db: AsyncSession,
    user: User,
    notification_id: uuid.UUID,
    *,
    expected_version: int | None,
    path: str,
) -> Notification:
    """Mark one of the user's visible notifications read (If-Match required, ADR-0008)."""
    notification = await repository.get_visible_notification(
        db, user, notification_id, for_update=True
    )
    if notification is None:
        if await repository.notification_exists(db, notification_id):
            await record_permission_denied(
                db,
                actor=user,
                method="POST",
                path=path,
                status_code=404,
                error_code="NOTIFICATION_NOT_FOUND",
                reason="Notification belongs to another user or its contract is not visible",
                entity_type="NOTIFICATION",
                entity_id=notification_id,
            )
        raise AppError(404, "NOTIFICATION_NOT_FOUND", "Notification not found.")

    check_expected_version(
        notification.version,
        expected_version,
        entity_label="Notification",
        error_code="STALE_NOTIFICATION_VERSION",
    )
    if notification.read_at is None:
        notification.read_at = datetime.now(UTC)
        notification.version += 1
        record_audit_event(
            db,
            entity_type="NOTIFICATION",
            entity_id=notification.id,
            contract_id=notification.contract_id,
            action=AuditAction.NOTIFICATION_READ,
            actor_user_id=user.id,
            details={"event_type": notification.event_type},
        )
    await db.flush()
    return notification


async def mark_all_read(db: AsyncSession, user: User) -> int:
    """Mark all of the user's visible unread notifications read; audit once when any changed."""
    updated = await repository.mark_all_read(db, user)
    if updated:
        record_audit_event(
            db,
            entity_type="NOTIFICATION",
            entity_id=user.id,
            action=AuditAction.NOTIFICATION_READ,
            actor_user_id=user.id,
            details={"scope": "ALL", "count": updated},
        )
    return updated


def milestone_threshold(days_to_notice: int) -> int | None:
    """Return the tightest 90/60/30 threshold crossed, or None outside 0..90 days."""
    if days_to_notice < 0:
        return None
    return next((t for t in MILESTONE_THRESHOLDS if days_to_notice <= t), None)


class _RunCounters:
    def __init__(self) -> None:
        self.milestone = 0
        self.escalation = 0
        self.emails = 0
        self.duplicates = 0

    def add(self, result: NotifyResult, *, escalation: bool) -> None:
        if result.notification_created:
            if escalation:
                self.escalation += 1
            else:
                self.milestone += 1
        else:
            self.duplicates += 1
        if result.email_logged:
            self.emails += 1


async def _send_milestone_reminders(db: AsyncSession, today: date, counters: _RunCounters) -> None:
    """S3: one reminder per contract per threshold to the owner and the next-action owner."""
    days_col = sql_days_to_notice(today)
    rows = (
        await db.execute(
            select(Contract, days_col.label("days"))
            .where(not_(sql_is_expired(today)), days_col >= 0, days_col <= MILESTONE_THRESHOLDS[-1])
            .order_by(Contract.notice_deadline.asc())
        )
    ).all()
    users = await _active_users(
        db,
        [uid for c, _ in rows for uid in (c.owner_user_id, c.next_action_owner_id)],
    )
    for contract, days in rows:
        threshold = milestone_threshold(int(days))
        if threshold is None:
            continue
        recipient_ids = dict.fromkeys([contract.owner_user_id, contract.next_action_owner_id])
        for uid in recipient_ids:
            recipient = users.get(uid)
            if recipient is None:
                continue
            result = await notify(
                db,
                recipient,
                contract=contract,
                event_type=f"NOTICE_REMINDER_{threshold}",
                title=f"Notice deadline in {int(days)} days: {contract.contract_ref}",
                body=(
                    f"{contract.contract_ref} – {contract.title} reaches its notice deadline on "
                    f"{contract.notice_deadline.isoformat()} ({threshold}-day reminder). "
                    "Decide on renewal or termination before then."
                ),
                dedupe_key=(
                    f"NOTICE_REMINDER_{threshold}:{contract.id}:"
                    f"{contract.notice_deadline.isoformat()}"
                ),
            )
            counters.add(result, escalation=False)


def _escalation_body(contract: Contract, days: int, overdue_reviews: int) -> str:
    reasons: list[str] = []
    if days < 0:
        reasons.append(f"notice deadline passed {-days} days ago ({contract.notice_deadline.isoformat()})")
    elif days <= AT_RISK_DAYS:
        reasons.append(f"notice deadline in {days} days ({contract.notice_deadline.isoformat()})")
    if overdue_reviews:
        plural = "s" if overdue_reviews > 1 else ""
        reasons.append(f"{overdue_reviews} overdue review{plural}")
    return f"{contract.contract_ref} – {contract.title} needs attention: {'; '.join(reasons)}."


async def _send_step_due_reminders(
    db: AsyncSession, today: date, counters: _RunCounters
) -> None:
    """T6: Notify active/pending step reviewers 2 days before step due_date (deduplicated per step + due_date)."""
    settings = get_review_settings()
    target_due = today + timedelta(days=settings.reminder_before_due_days)

    rows = (
        await db.execute(
            select(ReviewStep, ReviewCycle, Contract)
            .join(ReviewCycle, ReviewCycle.id == ReviewStep.cycle_id)
            .join(Contract, Contract.id == ReviewCycle.contract_id)
            .where(
                ReviewCycle.status == ReviewCycleStatus.IN_REVIEW,
                ReviewStep.status.in_(
                    [ReviewStepStatus.PENDING, ReviewStepStatus.IN_REVIEW]
                ),
                ReviewStep.due_date == target_due,
            )
        )
    ).all()

    users = await _active_users(db, (s.reviewer_user_id for s, _, _ in rows))
    for step, cycle, contract in rows:
        recipient = users.get(step.reviewer_user_id)
        if recipient is None or step.due_date is None:
            continue
        dedupe = f"REVIEW_DUE_SOON:{step.id}:{step.due_date.isoformat()}"
        result = await notify(
            db,
            recipient,
            contract=contract,
            event_type="REVIEW_DUE_SOON",
            title=f"Review due in {settings.reminder_before_due_days} days: {contract.contract_ref}",
            body=(
                f"Your {step.role.value.title()} review on {contract.contract_ref} – {contract.title} "
                f"is due on {step.due_date.isoformat()}."
            ),
            dedupe_key=dedupe,
        )
        counters.add(result, escalation=False)
        if result.notification_created:
            db.add(
                ReviewRoundEvent(
                    cycle_id=cycle.id,
                    round_no=cycle.current_round,
                    event_type="REMINDER_SENT",
                    step_id=step.id,
                    role=step.role,
                    payload={"due_date": step.due_date.isoformat(), "recipient_id": str(recipient.id)},
                )
            )


def _escalation_recipients_for_contract(
    contract: Contract,
    cycle: ReviewCycle,
    owners: dict[uuid.UUID, User],
    proc_users: list[User],
) -> dict[uuid.UUID, User]:
    candidates: dict[uuid.UUID, User] = {}
    owner = owners.get(contract.owner_user_id)
    if owner is not None:
        candidates[owner.id] = owner
    assigned_ids = {s.reviewer_user_id for s in cycle.steps}
    for pu in proc_users:
        visible_confidential = (
            contract.owner_user_id == pu.id
            or contract.created_by_user_id == pu.id
            or pu.id in assigned_ids
        )
        if not contract.confidential or visible_confidential:
            candidates[pu.id] = pu
    return candidates


async def _send_review_escalations(
    db: AsyncSession, today: date, counters: _RunCounters
) -> None:
    """T6: Escalate to owner + visible active PROCUREMENT when overdue OR notice_deadline <= 14d."""
    settings = get_review_settings()
    open_statuses = (
        ReviewCycleStatus.OPEN,
        ReviewCycleStatus.IN_REVIEW,
        ReviewCycleStatus.RETURNED,
    )
    overdue_exists = (
        select(ReviewStep.id)
        .where(
            ReviewStep.cycle_id == ReviewCycle.id,
            ReviewStep.status.in_(
                [ReviewStepStatus.PENDING, ReviewStepStatus.IN_REVIEW]
            ),
            ReviewStep.due_date.is_not(None),
            ReviewStep.due_date < today,
        )
        .exists()
    )
    rows = (
        await db.execute(
            select(ReviewCycle, Contract, overdue_exists.label("has_overdue"))
            .options(selectinload(ReviewCycle.steps))
            .join(Contract, Contract.id == ReviewCycle.contract_id)
            .where(
                ReviewCycle.status.in_(open_statuses),
                or_(
                    overdue_exists,
                    Contract.notice_deadline <= today + timedelta(days=settings.escalation_notice_days),
                ),
            )
        )
    ).all()
    if not rows:
        return

    proc_users = list(
        (
            await db.scalars(
                select(User)
                .where(User.role == UserRole.PROCUREMENT, User.active.is_(True))
                .order_by(User.email)
            )
        ).all()
    )
    owners = await _active_users(db, (c.owner_user_id for _, c, _ in rows))

    for cycle, contract, has_overdue in rows:
        days = (contract.notice_deadline - today).days
        reasons: list[str] = []
        if has_overdue:
            reasons.append("active review step overdue")
        if days <= settings.escalation_notice_days:
            reasons.append(f"notice deadline in {days} days ({contract.notice_deadline.isoformat()})")
        reason_text = "; ".join(reasons)

        candidates = _escalation_recipients_for_contract(contract, cycle, owners, proc_users)
        any_sent = False
        for recipient in candidates.values():
            result = await notify(
                db,
                recipient,
                contract=contract,
                event_type="REVIEW_ESCALATED",
                title=f"Review escalated: {contract.contract_ref}",
                body=f"{contract.contract_ref} - {contract.title} ({cycle.purpose.value}): {reason_text}.",
                dedupe_key=f"REVIEW_ESCALATED:{cycle.id}:{today.isoformat()}:{recipient.id}",
            )
            counters.add(result, escalation=True)
            any_sent = any_sent or result.notification_created

        if any_sent:
            db.add(
                ReviewRoundEvent(
                    cycle_id=cycle.id,
                    round_no=cycle.current_round,
                    event_type="ESCALATED",
                    reason=reason_text,
                    payload={"days_to_notice": days, "has_overdue": bool(has_overdue)},
                )
            )


async def _send_monday_escalations(db: AsyncSession, today: date, counters: _RunCounters) -> None:
    """S4: weekly escalation to Procurement & Admin, scoped by each recipient's visibility."""
    days_col = sql_days_to_notice(today)
    overdue_col = (
        select(func.count(ReviewStep.id))
        .select_from(ReviewStep)
        .join(ReviewCycle, ReviewCycle.id == ReviewStep.cycle_id)
        .where(
            ReviewCycle.contract_id == Contract.id,
            ReviewCycle.status == ReviewCycleStatus.IN_REVIEW,
            ReviewStep.status.in_([ReviewStepStatus.PENDING, ReviewStepStatus.IN_REVIEW]),
            ReviewStep.due_date < today,
        )
        .scalar_subquery()
    )
    candidate = (not_(sql_is_expired(today)), or_(days_col <= AT_RISK_DAYS, overdue_col > 0))
    iso = today.isocalendar()
    week = f"{iso.year}-W{iso.week:02d}"

    recipients = (
        await db.scalars(
            select(User)
            .where(User.role.in_(ESCALATION_ROLES), User.active.is_(True))
            .order_by(User.email)
        )
    ).all()
    for recipient in recipients:
        rows = (
            await db.execute(
                select(Contract, days_col.label("days"), overdue_col.label("overdue"))
                .where(*candidate, visibility_predicate(recipient))
                .order_by(Contract.notice_deadline.asc())
            )
        ).all()
        for contract, days, overdue in rows:
            result = await notify(
                db,
                recipient,
                contract=contract,
                event_type="ESCALATION",
                title=f"Escalation: {contract.contract_ref} needs attention",
                body=_escalation_body(contract, int(days), int(overdue or 0)),
                dedupe_key=f"ESCALATION:{contract.id}:{week}",
            )
            counters.add(result, escalation=True)


async def _send_compliance_reminders(
    db: AsyncSession, today: date, counters: _RunCounters
) -> None:
    """CC-08 M5: 60 / 30 / 0-day compliance expiry reminders to active Procurement users."""
    cutoff = today + timedelta(days=60)
    rows = (
        await db.execute(
            select(Document, Supplier.name)
            .join(Supplier, Document.supplier_id == Supplier.id)
            .where(
                Document.owner_type == DocumentOwnerType.SUPPLIER,
                Document.status == DocumentStatus.ACTIVE,
                Document.doc_type.in_(COMPLIANCE_DOC_TYPES),
                Document.expiry_date.is_not(None),
                Document.expiry_date <= cutoff,
            )
            .order_by(Document.expiry_date.asc())
        )
    ).all()
    if not rows:
        return

    procurement_users = (
        await db.scalars(
            select(User).where(User.role == UserRole.PROCUREMENT, User.active.is_(True))
        )
    ).all()
    if not procurement_users:
        return

    for doc, supplier_name in rows:
        if doc.expiry_date is None:
            continue
        days = (doc.expiry_date - today).days
        if days <= 0:
            event_type = "COMPLIANCE_EXPIRED"
            milestone = "0"
            title = f"Compliance expired: {supplier_name} – {doc.title}"
            body = (
                f"{supplier_name}'s {doc.doc_type.value} ({doc.title}) expired on "
                f"{doc.expiry_date.isoformat()}."
            )
        elif days <= 30:
            event_type = "COMPLIANCE_EXPIRING"
            milestone = "30"
            title = f"Compliance expires in {days} days: {supplier_name} – {doc.title}"
            body = (
                f"{supplier_name}'s {doc.doc_type.value} ({doc.title}) expires on "
                f"{doc.expiry_date.isoformat()} ({days} days remaining)."
            )
        else:
            event_type = "COMPLIANCE_EXPIRING"
            milestone = "60"
            title = f"Compliance expires in {days} days: {supplier_name} – {doc.title}"
            body = (
                f"{supplier_name}'s {doc.doc_type.value} ({doc.title}) expires on "
                f"{doc.expiry_date.isoformat()} ({days} days remaining)."
            )

        dedupe_key = f"{event_type}:{milestone}:{doc.id}:{doc.expiry_date.isoformat()}"
        for recipient in procurement_users:
            result = await notify(
                db,
                recipient,
                contract=None,
                event_type=event_type,
                title=title,
                body=body,
                dedupe_key=dedupe_key,
            )
            if result.notification_created:
                counters.milestone += 1
            else:
                counters.duplicates += 1
            if result.email_logged:
                counters.emails += 1


async def run_reminders(
    db: AsyncSession, actor: User, today: date | None = None
) -> dict[str, Any]:
    """S3 + S4 + T6 + CC-08: milestone, step due, compliance expiry, and escalation reminders."""
    run_date = today or business_today()
    is_monday = run_date.weekday() == 0
    counters = _RunCounters()

    await _send_milestone_reminders(db, run_date, counters)
    await _send_step_due_reminders(db, run_date, counters)
    await _send_review_escalations(db, run_date, counters)
    await _send_compliance_reminders(db, run_date, counters)
    if is_monday:
        await _send_monday_escalations(db, run_date, counters)

    summary: dict[str, Any] = {
        "run_date": run_date,
        "is_monday": is_monday,
        "milestone_notifications": counters.milestone,
        "escalation_notifications": counters.escalation,
        "emails_logged": counters.emails,
        "duplicates_skipped": counters.duplicates,
    }
    record_audit_event(
        db,
        entity_type="NOTIFICATION_JOB",
        entity_id=actor.id,
        action=AuditAction.REMINDERS_RUN,
        actor_user_id=actor.id,
        details={**summary, "run_date": run_date.isoformat()},
    )
    return summary

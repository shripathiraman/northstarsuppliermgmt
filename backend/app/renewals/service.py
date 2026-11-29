"""Business logic for the contract renewal workflow (CC-04)."""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.buckets import business_today
from app.contracts.models import Contract
from app.core.audit import record_audit_event, record_permission_denied
from app.core.concurrency import check_expected_version
from app.core.enums import (
    ApprovalStatus,
    ApproverRole,
    AuditAction,
    ContractStatus,
    NoticeMethod,
    RenewalCaseStatus,
    RenewalDecision,
    UserRole,
)
from app.core.exceptions import AppError
from app.notifications import service as notification_service
from app.renewals import repository
from app.renewals.models import RenewalCase, RenewalReview
from app.renewals.schemas import DueRenewalItemOut, RenewalReviewerIn
from app.users.models import User

ELIGIBLE_CONTRACT_STATUSES = {
    ContractStatus.APPROVED,
    ContractStatus.SIGNED,
    ContractStatus.ACTIVE,
}
RENEWAL_WINDOW_DAYS = 120


async def start_renewal(
    db: AsyncSession,
    *,
    contract: Contract,
    reason: str,
    actor: User,
    expected_version: int,
    request_path: str,
    request_method: str,
    commit: bool = True,
) -> RenewalCase:
    """Start a renewal case on an eligible contract (T1, R3, B4)."""
    is_allowed = (
        actor.role in (UserRole.PROCUREMENT, UserRole.ADMIN)
        or contract.owner_user_id == actor.id
    )
    if not is_allowed:
        await record_permission_denied(
            db,
            actor=actor,
            method=request_method,
            path=request_path,
            status_code=403,
            error_code="FORBIDDEN",
            reason="Only Procurement, Admin, or the contract owner can start a renewal",
            entity_type="CONTRACT",
            entity_id=contract.id,
        )
        raise AppError(
            403,
            "FORBIDDEN",
            "Only Procurement, Admin, or the contract owner can start a renewal",
        )

    check_expected_version(
        contract.version,
        expected_version,
        entity_label="Contract",
    )

    if contract.status not in ELIGIBLE_CONTRACT_STATUSES:
        raise AppError(
            422,
            "RENEWAL_NOT_ELIGIBLE",
            f"Cannot start renewal for contract in status {contract.status.value}",
        )

    today = business_today()
    if contract.expiry_date < today:
        raise AppError(
            422,
            "RENEWAL_NOT_ELIGIBLE",
            "Cannot start renewal for an expired contract",
        )

    days_to_notice = (contract.notice_deadline - today).days
    if days_to_notice > RENEWAL_WINDOW_DAYS:
        raise AppError(
            422,
            "RENEWAL_WINDOW_NOT_OPEN",
            f"Notice deadline is {days_to_notice} days away (must be within {RENEWAL_WINDOW_DAYS} days)",
        )

    existing = await repository.get_open_case_for_contract(db, contract.id)
    if existing is not None:
        raise AppError(
            409,
            "RENEWAL_ALREADY_OPEN",
            "An open renewal case already exists for this contract",
            details={"renewal_case_id": str(existing.id)},
        )

    cleaned_reason = reason.strip()
    if not cleaned_reason:
        raise AppError(422, "VALIDATION_ERROR", "Renewal reason cannot be blank")

    case = RenewalCase(
        contract_id=contract.id,
        status=RenewalCaseStatus.OPEN.value,
        started_by=actor.id,
        reason=cleaned_reason,
    )
    db.add(case)
    await db.flush()

    previous_next_action = (
        {
            "text": contract.next_action_text,
            "owner_id": str(contract.next_action_owner_id)
            if contract.next_action_owner_id
            else None,
            "due_date": contract.next_action_due.isoformat()
            if contract.next_action_due
            else None,
        }
        if contract.next_action_text
        else None
    )

    contract.next_action_text = "Renewal review"
    contract.next_action_owner_id = actor.id
    contract.next_action_due = contract.notice_deadline
    contract.version += 1

    record_audit_event(
        db,
        entity_type="RENEWAL_CASE",
        entity_id=case.id,
        contract_id=contract.id,
        action=AuditAction.RENEWAL_STARTED,
        actor_user_id=actor.id,
        details={
            "reason": cleaned_reason,
            "contract_ref": contract.contract_ref,
            "previous_next_action": previous_next_action,
        },
    )

    if commit:
        await db.commit()
        await db.refresh(case)
    else:
        await db.flush()
    loaded = await repository.get_renewal_case_by_id(db, case.id)
    return loaded or case


async def list_contract_renewals(
    db: AsyncSession, contract: Contract
) -> list[RenewalCase]:
    """Return all renewal cases for a visible contract, newest first."""
    return await repository.list_cases_for_contract(db, contract.id)


async def _notify_user_ids(
    db: AsyncSession,
    user_ids: list,
    *,
    contract: Contract,
    event_type: str,
    title: str,
    body: str,
    dedupe_prefix: str,
) -> None:
    users = await repository.get_active_users_by_ids(db, user_ids)
    for uid in dict.fromkeys(user_ids):
        user = users.get(uid)
        if user is None:
            continue
        await notification_service.notify(
            db,
            user,
            contract=contract,
            event_type=event_type,
            title=title,
            body=body,
            dedupe_key=f"{dedupe_prefix}:{uid}",
        )


def _validate_reviewer_assignments(
    reviewers: list[RenewalReviewerIn],
    active_users: dict[uuid.UUID, User],
    notice_deadline: date,
    today: date,
) -> None:
    """Validate reviewer role matching and due dates."""
    for r in reviewers:
        u = active_users[r.user_id]
        if u.role in (UserRole.ADMIN, UserRole.BUSINESS_OWNER) or u.role.value != r.role.value:
            raise AppError(
                422,
                "REVIEWER_ROLE_MISMATCH",
                f"{u.full_name} ({u.role.value}) cannot be assigned as a {r.role.value} reviewer",
            )
        if r.due_date is None:
            continue
        if r.due_date < today:
            raise AppError(422, "INVALID_DUE_DATE", "Reviewer due date cannot be in the past")
        if notice_deadline >= today and r.due_date > notice_deadline:
            raise AppError(
                422,
                "INVALID_DUE_DATE",
                "Reviewer due date cannot be after the contract notice deadline",
            )


async def assign_reviewers(
    db: AsyncSession,
    *,
    case: RenewalCase,
    contract: Contract,
    reviewers: list[RenewalReviewerIn],
    actor: User,
    expected_version: int,
    commit: bool = True,
) -> RenewalCase:
    """Assign renewal reviewers (PROCUREMENT/ADMIN, T2)."""
    check_expected_version(case.version, expected_version, entity_label="RenewalCase")
    if case.status not in (RenewalCaseStatus.OPEN.value, RenewalCaseStatus.IN_REVIEW.value):
        raise AppError(
            409,
            "INVALID_STATUS",
            f"Cannot assign reviewers when renewal case is {case.status}",
        )

    user_ids = [r.user_id for r in reviewers]
    if len(set(user_ids)) != len(user_ids):
        raise AppError(422, "VALIDATION_ERROR", "Duplicate reviewer user_id is not allowed")

    if contract.owner_user_id in user_ids or case.started_by in user_ids:
        raise AppError(
            422,
            "REVIEWER_CONFLICT",
            "Contract owner and renewal starter cannot be assigned as reviewers",
        )

    if not any(r.role in (ApproverRole.FINANCE, ApproverRole.LEGAL) for r in reviewers):
        raise AppError(
            422,
            "REVIEWER_ROLE_REQUIRED",
            "At least one FINANCE or LEGAL reviewer is required",
        )

    active_users = await repository.get_active_users_by_ids(db, user_ids)
    if len(active_users) != len(user_ids):
        raise AppError(422, "VALIDATION_ERROR", "One or more reviewers were not found or inactive")

    today = business_today()
    default_due = (
        min(today + timedelta(days=5), contract.notice_deadline)
        if contract.notice_deadline >= today
        else contract.notice_deadline
    )
    _validate_reviewer_assignments(reviewers, active_users, contract.notice_deadline, today)

    current_ver = await repository.get_current_contract_version(db, contract.id)
    new_reviews = [
        RenewalReview(
            renewal_case_id=case.id,
            reviewer_user_id=r.user_id,
            reviewer_role=r.role,
            sequence=r.sequence if r.sequence is not None else idx,
            status=ApprovalStatus.PENDING,
            contract_version_id=current_ver.id if current_ver else None,
            due_date=r.due_date if r.due_date is not None else default_due,
        )
        for idx, r in enumerate(reviewers, start=1)
    ]
    await repository.replace_case_reviews(db, case.id, new_reviews)

    case.status = RenewalCaseStatus.IN_REVIEW.value
    case.version += 1

    record_audit_event(
        db,
        entity_type="RENEWAL_CASE",
        entity_id=case.id,
        contract_id=contract.id,
        action=AuditAction.RENEWAL_REVIEWERS_ASSIGNED,
        actor_user_id=actor.id,
        details={
            "reviewers": [
                {"user_id": str(r.user_id), "role": r.role.value} for r in reviewers
            ],
            "contract_version_id": str(current_ver.id) if current_ver else None,
        },
    )

    await _notify_user_ids(
        db,
        user_ids,
        contract=contract,
        event_type="RENEWAL_REVIEW_ASSIGNED",
        title=f"Renewal review assigned: {contract.contract_ref}",
        body=f"You have been assigned to review the renewal for {contract.title}.",
        dedupe_prefix=f"RENEWAL_REVIEW_ASSIGNED:{case.id}:v{case.version}",
    )

    if commit:
        await db.commit()
    else:
        await db.flush()
    loaded = await repository.get_renewal_case_by_id(db, case.id)
    return loaded or case


async def submit_review_decision(
    db: AsyncSession,
    *,
    case: RenewalCase,
    contract: Contract,
    decision: ApprovalStatus,
    reason: str | None,
    expected_version_id,
    actor: User,
    expected_version: int,
    request_path: str,
    request_method: str,
    commit: bool = True,
) -> RenewalCase:
    """Record an assigned reviewer's DONE or RETURNED decision (T2, R2)."""
    if decision not in (ApprovalStatus.DONE, ApprovalStatus.RETURNED):
        raise AppError(422, "VALIDATION_ERROR", "Review decision must be DONE or RETURNED")
    if decision == ApprovalStatus.RETURNED and (reason is None or not reason.strip()):
        raise AppError(
            422,
            "RETURN_REASON_REQUIRED",
            "A reason is required when returning a renewal review",
        )

    my_review = next((r for r in case.reviews if r.reviewer_user_id == actor.id), None)
    if my_review is None:
        await record_permission_denied(
            db,
            actor=actor,
            method=request_method,
            path=request_path,
            status_code=403,
            error_code="PERMISSION_DENIED",
            reason="Only an assigned renewal reviewer can submit a review decision",
            entity_type="RENEWAL_CASE",
            entity_id=case.id,
            contract_id=contract.id,
        )
        raise AppError(
            403,
            "PERMISSION_DENIED",
            "Only an assigned renewal reviewer can submit a review decision",
        )

    check_expected_version(case.version, expected_version, entity_label="RenewalCase")
    if case.status != RenewalCaseStatus.IN_REVIEW.value:
        raise AppError(
            409,
            "INVALID_STATUS",
            f"Renewal case is {case.status} and cannot accept review decisions",
        )

    current_ver = await repository.get_current_contract_version(db, contract.id)
    if (
        current_ver is None
        or current_ver.id != expected_version_id
        or (my_review.contract_version_id is not None and my_review.contract_version_id != current_ver.id)
    ):
        raise AppError(
            409,
            "DOCUMENT_CHANGED",
            "The contract document version changed; reload and review the latest version",
        )

    cleaned_reason = reason.strip() if reason else None
    my_review.status = decision
    my_review.decision_reason = cleaned_reason
    my_review.contract_version_id = current_ver.id
    my_review.decided_at = datetime.now(UTC)

    case.version += 1
    if decision == ApprovalStatus.RETURNED:
        case.status = RenewalCaseStatus.OPEN.value
        case.returned_at_version_no = current_ver.version_no
        await _notify_user_ids(
            db,
            [contract.owner_user_id, case.started_by],
            contract=contract,
            event_type="RENEWAL_REVIEW_RETURNED",
            title=f"Renewal review returned: {contract.contract_ref}",
            body=f"Returned by {actor.full_name}: {cleaned_reason}",
            dedupe_prefix=f"RENEWAL_REVIEW_RETURNED:{case.id}:v{case.version}",
        )
    elif all(r.status == ApprovalStatus.DONE for r in case.reviews):
        await _notify_user_ids(
            db,
            [contract.owner_user_id],
            contract=contract,
            event_type="RENEWAL_REVIEWS_DONE",
            title=f"All renewal reviews complete: {contract.contract_ref}",
            body=f"All assigned reviewers approved renewal for {contract.title}. Ready for owner recommendation.",
            dedupe_prefix=f"RENEWAL_REVIEWS_DONE:{case.id}:v{case.version}",
        )

    record_audit_event(
        db,
        entity_type="RENEWAL_CASE",
        entity_id=case.id,
        contract_id=contract.id,
        action=AuditAction.RENEWAL_REVIEW_DECIDED,
        actor_user_id=actor.id,
        details={
            "decision": decision.value,
            "reason": cleaned_reason,
            "version_no": current_ver.version_no,
            "contract_version_id": str(current_ver.id),
        },
    )

    if commit:
        await db.commit()
    else:
        await db.flush()
    loaded = await repository.get_renewal_case_by_id(db, case.id)
    return loaded or case


async def resubmit_renewal(
    db: AsyncSession,
    *,
    case: RenewalCase,
    contract: Contract,
    actor: User,
    expected_version: int,
    note: str,
    proposed_value: Decimal | None = None,
    proposed_currency: str | None = None,
    proposed_expiry_date: date | None = None,
    proposed_notice_period_days: int | None = None,
    commit: bool = True,
) -> RenewalCase:
    """Resubmit a returned renewal case after fixes (B2, PROCUREMENT/ADMIN)."""
    check_expected_version(case.version, expected_version, entity_label="RenewalCase")
    has_return = any(r.status == ApprovalStatus.RETURNED for r in case.reviews)
    if case.status != RenewalCaseStatus.OPEN.value or not has_return:
        raise AppError(
            409,
            "INVALID_STATUS",
            "Resubmit is only allowed when the renewal case is OPEN after a returned review",
        )

    cleaned_note = note.strip()
    if not cleaned_note:
        raise AppError(
            422,
            "RESUBMIT_NOTE_REQUIRED",
            "A response note is required when resubmitting a returned renewal",
        )

    if proposed_expiry_date is not None and proposed_expiry_date <= contract.expiry_date:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            "Proposed expiry date must be strictly after the current expiry_date",
            details=[{"field": "proposed_expiry_date", "issue": "must be after current expiry_date"}],
        )

    cleaned_currency = proposed_currency.strip().upper() if proposed_currency else None

    previous_reasons = [
        {
            "reviewer_user_id": str(r.reviewer_user_id),
            "reviewer_role": r.reviewer_role.value,
            "reason": r.decision_reason,
        }
        for r in case.reviews
        if r.status == ApprovalStatus.RETURNED
    ]
    current_ver = await repository.get_current_contract_version(db, contract.id)
    new_version_uploaded = bool(
        current_ver
        and case.returned_at_version_no is not None
        and current_ver.version_no > case.returned_at_version_no
    )

    terms_changed = any(
        [
            proposed_value is not None and proposed_value != (case.proposed_value if case.proposed_value is not None else contract.value),
            cleaned_currency is not None and cleaned_currency != (case.proposed_currency or contract.currency),
            proposed_expiry_date is not None and proposed_expiry_date != case.proposed_expiry_date,
            proposed_notice_period_days is not None and proposed_notice_period_days != (case.proposed_notice_period_days if case.proposed_notice_period_days is not None else contract.notice_period_days),
        ]
    )
    if not new_version_uploaded and not terms_changed:
        raise AppError(
            422,
            "NO_CHANGES_MADE",
            "Upload a new document version or update at least one proposed renewal term before resubmitting.",
        )

    today = business_today()
    days_to_notice = (contract.notice_deadline - today).days
    next_resubmit_count = case.resubmit_count + 1
    if days_to_notice <= 3 and next_resubmit_count >= 2 and actor.role != UserRole.ADMIN:
        raise AppError(
            422,
            "RENEWAL_ESCALATION_REQUIRED",
            f"Notice deadline is in {days_to_notice} day(s) after multiple returns; an Admin must escalate or override.",
        )

    for review in case.reviews:
        if not new_version_uploaded and review.status == ApprovalStatus.DONE:
            # Preserve existing DONE approvals when the underlying document did not change.
            continue
        review.status = ApprovalStatus.PENDING
        review.decision_reason = None
        review.decided_at = None
        review.contract_version_id = current_ver.id if current_ver else None

    case.status = RenewalCaseStatus.IN_REVIEW.value
    case.resubmit_note = cleaned_note
    case.resubmit_count = next_resubmit_count
    case.last_return_reasons = previous_reasons
    case.proposed_value = proposed_value
    case.proposed_currency = cleaned_currency
    case.proposed_expiry_date = proposed_expiry_date
    case.proposed_notice_period_days = proposed_notice_period_days
    case.version += 1

    record_audit_event(
        db,
        entity_type="RENEWAL_CASE",
        entity_id=case.id,
        contract_id=contract.id,
        action=AuditAction.RENEWAL_RESUBMITTED,
        actor_user_id=actor.id,
        details={
            "resubmit_note": cleaned_note,
            "new_version_uploaded": new_version_uploaded,
            "previous_return_reasons": previous_reasons,
            "version_no": current_ver.version_no if current_ver else None,
            "proposed_value": str(proposed_value) if proposed_value is not None else None,
            "proposed_currency": cleaned_currency,
            "proposed_expiry_date": str(proposed_expiry_date) if proposed_expiry_date else None,
            "proposed_notice_period_days": proposed_notice_period_days,
        },
    )

    await _notify_user_ids(
        db,
        [r.reviewer_user_id for r in case.reviews],
        contract=contract,
        event_type="RENEWAL_REVIEW_ASSIGNED",
        title=f"Renewal resubmitted for review: {contract.contract_ref}",
        body=f"The renewal for {contract.title} has been resubmitted: {cleaned_note}",
        dedupe_prefix=f"RENEWAL_RESUBMITTED:{case.id}:v{case.version}",
    )

    if days_to_notice <= 7 or next_resubmit_count >= 2:
        escalation_ids = list(
            (
                await db.scalars(
                    select(User.id).where(
                        User.active.is_(True),
                        User.role.in_([UserRole.ADMIN, UserRole.PROCUREMENT]),
                    )
                )
            ).all()
        )
        record_audit_event(
            db,
            entity_type="RENEWAL_CASE",
            entity_id=case.id,
            contract_id=contract.id,
            action=AuditAction.RENEWAL_ESCALATED,
            actor_user_id=actor.id,
            details={
                "days_to_notice": days_to_notice,
                "resubmit_count": next_resubmit_count,
            },
        )
        await _notify_user_ids(
            db,
            escalation_ids,
            contract=contract,
            event_type="RENEWAL_ESCALATED",
            title=f"Urgent renewal escalation: {contract.contract_ref}",
            body=(
                f"Renewal for {contract.title} was resubmitted (round {next_resubmit_count}) "
                f"with {days_to_notice} day(s) to notice deadline."
            ),
            dedupe_prefix=f"RENEWAL_ESCALATED:{case.id}:v{case.version}",
        )

    if commit:
        await db.commit()
    else:
        await db.flush()
    loaded = await repository.get_renewal_case_by_id(db, case.id)
    return loaded or case


async def submit_recommendation(
    db: AsyncSession,
    *,
    case: RenewalCase,
    contract: Contract,
    recommendation: RenewalDecision,
    reason: str,
    actor: User,
    expected_version: int,
    request_path: str,
    request_method: str,
    commit: bool = True,
) -> RenewalCase:
    """Record the contract owner's recommendation once all reviews are DONE (T3)."""
    if contract.owner_user_id != actor.id:
        await record_permission_denied(
            db,
            actor=actor,
            method=request_method,
            path=request_path,
            status_code=403,
            error_code="FORBIDDEN",
            reason="Only the contract owner can submit a renewal recommendation",
            entity_type="RENEWAL_CASE",
            entity_id=case.id,
            contract_id=contract.id,
        )
        raise AppError(
            403,
            "FORBIDDEN",
            "Only the contract owner can submit a renewal recommendation",
        )

    check_expected_version(case.version, expected_version, entity_label="RenewalCase")
    if case.status != RenewalCaseStatus.IN_REVIEW.value:
        raise AppError(
            409,
            "INVALID_STATUS",
            f"Cannot recommend when renewal case is {case.status}",
        )
    if not case.reviews or not all(r.status == ApprovalStatus.DONE for r in case.reviews):
        raise AppError(
            409,
            "REVIEWS_NOT_COMPLETE",
            "All renewal reviews must be DONE before submitting a recommendation",
        )

    cleaned_reason = reason.strip()
    if not cleaned_reason:
        raise AppError(422, "VALIDATION_ERROR", "Recommendation reason cannot be blank")

    case.recommendation = recommendation.value
    case.recommendation_reason = cleaned_reason
    case.recommended_by = actor.id
    case.recommended_at = datetime.now(UTC)
    case.version += 1

    record_audit_event(
        db,
        entity_type="RENEWAL_CASE",
        entity_id=case.id,
        contract_id=contract.id,
        action=AuditAction.RENEWAL_RECOMMENDED,
        actor_user_id=actor.id,
        details={"recommendation": recommendation.value, "reason": cleaned_reason},
    )

    if commit:
        await db.commit()
    else:
        await db.flush()
    loaded = await repository.get_renewal_case_by_id(db, case.id)
    return loaded or case


def _apply_final_decision_to_contract(
    contract: Contract,
    *,
    decision: RenewalDecision,
    new_expiry_date: date | None,
    new_notice_period_days: int | None,
    proposed_value: Decimal | None = None,
    proposed_currency: str | None = None,
    actor: User,
) -> None:
    if decision == RenewalDecision.RENEW:
        if new_expiry_date is None or new_expiry_date <= contract.expiry_date:
            raise AppError(
                422,
                "VALIDATION_ERROR",
                "RENEW requires new_expiry_date strictly after the current expiry_date",
                details=[{"field": "new_expiry_date", "issue": "must be after current expiry_date"}],
            )
        # Expiry and amended commercial terms are held on the RenewalCase and applied
        # to the Contract only once the signed renewal copy is uploaded and approved.
        contract.next_action_text = "Upload signed renewal copy"
        contract.next_action_owner_id = contract.owner_user_id
    elif decision == RenewalDecision.TERMINATE:
        contract.next_action_text = "Send termination notice"
        contract.next_action_owner_id = actor.id
    else:
        contract.next_action_text = "Renegotiate terms - upload new draft"
        contract.next_action_owner_id = contract.owner_user_id
    contract.version += 1


async def submit_final_decision(
    db: AsyncSession,
    *,
    case: RenewalCase,
    contract: Contract,
    decision: RenewalDecision,
    reason: str,
    new_expiry_date: date | None,
    new_notice_period_days: int | None,
    actor: User,
    expected_version: int,
    request_path: str,
    request_method: str,
    commit: bool = True,
) -> RenewalCase:
    """Record authorised final renewal decision (R1, R4, B3, Q64)."""
    if case.status == RenewalCaseStatus.DECIDED.value or case.decision is not None:
        raise AppError(
            409,
            "RENEWAL_ALREADY_DECIDED",
            "Final renewal decision has already been recorded",
        )

    reviewer_ids = {r.reviewer_user_id for r in case.reviews}
    if actor.id == case.recommended_by or actor.id in reviewer_ids:
        await record_permission_denied(
            db,
            actor=actor,
            method=request_method,
            path=request_path,
            status_code=403,
            error_code="SELF_DECISION_NOT_ALLOWED",
            reason="Recommending owner or renewal reviewers cannot record the final decision",
            entity_type="RENEWAL_CASE",
            entity_id=case.id,
            contract_id=contract.id,
        )
        raise AppError(
            403,
            "SELF_DECISION_NOT_ALLOWED",
            "The recommending owner or a renewal reviewer cannot record the final decision",
        )

    check_expected_version(case.version, expected_version, entity_label="RenewalCase")
    if case.status != RenewalCaseStatus.IN_REVIEW.value:
        raise AppError(
            409,
            "INVALID_STATUS",
            f"Cannot decide when renewal case is {case.status}",
        )
    if not case.reviews or not all(r.status == ApprovalStatus.DONE for r in case.reviews):
        raise AppError(
            409,
            "REVIEWS_NOT_COMPLETE",
            "All renewal reviews must be DONE before recording a final decision",
        )

    cleaned_reason = reason.strip()
    if not cleaned_reason:
        raise AppError(422, "VALIDATION_ERROR", "Decision reason cannot be blank")

    effective_expiry = new_expiry_date if new_expiry_date is not None else case.proposed_expiry_date
    effective_notice = (
        new_notice_period_days
        if new_notice_period_days is not None
        else case.proposed_notice_period_days
    )

    _apply_final_decision_to_contract(
        contract,
        decision=decision,
        new_expiry_date=effective_expiry,
        new_notice_period_days=effective_notice,
        proposed_value=case.proposed_value,
        proposed_currency=case.proposed_currency,
        actor=actor,
    )

    case.status = RenewalCaseStatus.DECIDED.value
    case.decision = decision.value
    case.decision_reason = cleaned_reason
    case.decided_by = actor.id
    case.decided_at = datetime.now(UTC)
    case.new_expiry_date = effective_expiry if decision == RenewalDecision.RENEW else None
    case.new_notice_period_days = (
        effective_notice if decision == RenewalDecision.RENEW else None
    )
    case.version += 1

    record_audit_event(
        db,
        entity_type="RENEWAL_CASE",
        entity_id=case.id,
        contract_id=contract.id,
        action=AuditAction.RENEWAL_DECIDED,
        actor_user_id=actor.id,
        details={
            "decision": decision.value,
            "reason": cleaned_reason,
            "new_expiry_date": str(new_expiry_date) if new_expiry_date else None,
            "new_notice_period_days": new_notice_period_days,
        },
    )

    procurement_ids = await repository.get_active_procurement_user_ids(db)
    recipients = [contract.owner_user_id, *[r.reviewer_user_id for r in case.reviews], *procurement_ids]
    await _notify_user_ids(
        db,
        recipients,
        contract=contract,
        event_type="RENEWAL_DECIDED",
        title=f"Renewal decision recorded ({decision.value}): {contract.contract_ref}",
        body=f"Final decision {decision.value} recorded by {actor.full_name}: {cleaned_reason}",
        dedupe_prefix=f"RENEWAL_DECIDED:{case.id}",
    )

    if commit:
        await db.commit()
    else:
        await db.flush()
    loaded = await repository.get_renewal_case_by_id(db, case.id)
    return loaded or case


async def record_notice_proof(
    db: AsyncSession,
    *,
    case: RenewalCase,
    contract: Contract,
    sent_at: datetime,
    method: NoticeMethod,
    reference: str,
    actor: User,
    expected_version: int,
    request_path: str,
    request_method: str,
    commit: bool = True,
) -> RenewalCase:
    """Record notice-sent proof for a decided renewal case (T4, Q27, Q64)."""
    is_allowed = (
        actor.role in (UserRole.PROCUREMENT, UserRole.ADMIN)
        or contract.owner_user_id == actor.id
    )
    if not is_allowed:
        await record_permission_denied(
            db,
            actor=actor,
            method=request_method,
            path=request_path,
            status_code=403,
            error_code="FORBIDDEN",
            reason="Only Procurement, Admin, or the contract owner can record notice proof",
            entity_type="RENEWAL_CASE",
            entity_id=case.id,
            contract_id=contract.id,
        )
        raise AppError(
            403,
            "FORBIDDEN",
            "Only Procurement, Admin, or the contract owner can record notice proof",
        )

    if case.notice_sent_at is not None:
        raise AppError(
            409,
            "NOTICE_ALREADY_RECORDED",
            "Notice proof has already been recorded for this renewal case",
        )

    check_expected_version(case.version, expected_version, entity_label="RenewalCase")
    if case.status != RenewalCaseStatus.DECIDED.value:
        raise AppError(
            409,
            "INVALID_STATUS",
            "Notice proof can only be recorded after the final decision",
        )
    if case.decision == RenewalDecision.RENEW.value:
        raise AppError(
            422,
            "NOTICE_NOT_APPLICABLE",
            "Notice proof is not applicable when the renewal decision is RENEW",
        )

    cleaned_ref = reference.strip()
    if not cleaned_ref:
        raise AppError(422, "VALIDATION_ERROR", "Notice reference cannot be blank")

    if sent_at.date() > business_today():
        raise AppError(
            422,
            "INVALID_SENT_DATE",
            "Notice sent date cannot be in the future",
            details=[{"field": "sent_at", "issue": "cannot be in the future"}],
        )

    on_time = sent_at.date() <= contract.notice_deadline
    case.notice_sent_at = sent_at
    case.notice_method = method.value
    case.notice_reference = cleaned_ref
    case.notice_on_time = on_time
    case.version += 1

    if case.decision == RenewalDecision.TERMINATE.value:
        contract.status = ContractStatus.TERMINATED
        contract.next_action_text = None
        contract.next_action_owner_id = None
        contract.version += 1

    record_audit_event(
        db,
        entity_type="RENEWAL_CASE",
        entity_id=case.id,
        contract_id=contract.id,
        action=AuditAction.RENEWAL_NOTICE_RECORDED,
        actor_user_id=actor.id,
        details={
            "method": method.value,
            "reference": cleaned_ref,
            "sent_at": sent_at.isoformat(),
            "notice_on_time": on_time,
        },
    )

    if commit:
        await db.commit()
    else:
        await db.flush()
    loaded = await repository.get_renewal_case_by_id(db, case.id)
    return loaded or case


async def list_due_renewals(
    db: AsyncSession, actor: User, *, days: int
) -> list[DueRenewalItemOut]:
    """Return visible contracts with notice deadline within N days and their renewal state."""
    today = business_today()
    rows = await repository.list_due_renewal_contracts(db, actor, today=today, days=days)
    items: list[DueRenewalItemOut] = []
    for contract, supplier_name, cases in rows:
        open_case = next(
            (c for c in cases if c.status in (RenewalCaseStatus.OPEN.value, RenewalCaseStatus.IN_REVIEW.value)),
            None,
        )
        decided_case = next(
            (c for c in cases if c.status == RenewalCaseStatus.DECIDED.value),
            None,
        )
        if open_case is not None:
            state = "open"
            case_id = open_case.id
        elif decided_case is not None:
            state = "decided"
            case_id = decided_case.id
        else:
            state = "none"
            case_id = None
        items.append(
            DueRenewalItemOut(
                contract_id=contract.id,
                contract_ref=contract.contract_ref,
                title=contract.title,
                supplier_name=supplier_name,
                status=contract.status.value,
                expiry_date=contract.expiry_date,
                notice_deadline=contract.notice_deadline,
                days_to_notice=(contract.notice_deadline - today).days,
                renewal_state=state,
                renewal_case_id=case_id,
            )
        )
    return items

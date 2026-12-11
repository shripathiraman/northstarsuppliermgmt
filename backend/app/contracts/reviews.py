"""Shared review-reset rule used when a contract's document or commercial terms change (CC-06)."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.models import Contract
from app.core.audit import record_audit_event
from app.core.enums import (
    ApproverRole,
    AuditAction,
    ContractStatus,
    ReviewCycleStatus,
    ReviewStepStatus,
)
from app.reviews.config import SECURITY_TRIGGER_CATEGORIES
from app.reviews.models import ReviewCycle, ReviewStep
from app.users.models import User

REVIEWABLE_STATUSES = frozenset(
    {ContractStatus.DRAFT, ContractStatus.IN_REVIEW, ContractStatus.APPROVED}
)

_COMMERCIAL_FIELDS = frozenset({"value", "currency", "uplift"})
_DATE_NOTICE_FIELDS = frozenset(
    {"start_date", "effective_date", "expiry_date", "notice_period_days", "auto_renewal"}
)


def _affected_roles_for_change(
    contract: Contract,
    steps: list[ReviewStep],
    *,
    changed_fields: set[str] | None,
    new_version_uploaded: bool,
) -> set[ApproverRole]:
    affected: set[ApproverRole] = set()
    if new_version_uploaded:
        affected.add(ApproverRole.LEGAL)
        if contract.category in SECURITY_TRIGGER_CATEGORIES:
            affected.add(ApproverRole.SECURITY)
    if changed_fields:
        if changed_fields & _COMMERCIAL_FIELDS:
            affected.add(ApproverRole.FINANCE)
        if changed_fields & _DATE_NOTICE_FIELDS:
            affected.add(ApproverRole.LEGAL)
            affected.add(ApproverRole.FINANCE)
    return affected or {s.role for s in steps}


async def reset_completed_reviews(
    db: AsyncSession,
    contract: Contract,
    actor: User,
    *,
    changed_fields: set[str] | None = None,
    new_version_uploaded: bool = False,
) -> list[dict[str, str]]:
    """Reset affected review steps on an active ReviewCycle when terms or draft doc change."""
    if contract.status not in REVIEWABLE_STATUSES:
        return []

    cycle = await db.scalar(
        select(ReviewCycle)
        .where(
            ReviewCycle.contract_id == contract.id,
            ReviewCycle.status.in_(
                [ReviewCycleStatus.OPEN, ReviewCycleStatus.IN_REVIEW, ReviewCycleStatus.RETURNED]
            ),
        )
        .order_by(ReviewCycle.round_no.desc())
        .limit(1)
    )
    if cycle is None:
        return []

    steps = list(
        (
            await db.scalars(
                select(ReviewStep)
                .where(ReviewStep.cycle_id == cycle.id)
                .order_by(ReviewStep.sequence.asc())
            )
        ).all()
    )
    affected_roles = _affected_roles_for_change(
        contract, steps, changed_fields=changed_fields, new_version_uploaded=new_version_uploaded
    )

    reset_info: list[dict[str, str]] = []
    for step in steps:
        if step.role in affected_roles and step.status in (
            ReviewStepStatus.APPROVED,
            ReviewStepStatus.RETURNED,
        ):
            reset_info.append(
                {
                    "step_id": str(step.id),
                    "reviewer_user_id": str(step.reviewer_user_id),
                    "role": step.role.value,
                    "previous_status": step.status.value,
                }
            )
            step.status = ReviewStepStatus.PENDING
            step.decision = None
            step.decision_category = None
            step.decision_reason = None
            step.decided_at = None

    if cycle.status == ReviewCycleStatus.IN_REVIEW and not any(
        s.status == ReviewStepStatus.IN_REVIEW for s in steps
    ):
        first_pending = next((s for s in steps if s.status == ReviewStepStatus.PENDING), None)
        if first_pending is not None:
            first_pending.status = ReviewStepStatus.IN_REVIEW

    if contract.status == ContractStatus.APPROVED:
        contract.status = ContractStatus.IN_REVIEW
        record_audit_event(
            db,
            entity_type="CONTRACT",
            entity_id=contract.id,
            contract_id=contract.id,
            action=AuditAction.CONTRACT_UPDATED,
            actor_user_id=actor.id,
            details={"changed_fields": ["status"]},
        )

    return reset_info

"""Shared review-reset rule used when a contract's document or commercial terms change."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.models import Contract, ContractApproval
from app.core.audit import record_audit_event
from app.core.enums import ApprovalStatus, AuditAction, ContractStatus
from app.users.models import User

REVIEWABLE_STATUSES = frozenset(
    {ContractStatus.DRAFT, ContractStatus.IN_REVIEW, ContractStatus.APPROVED}
)


async def reset_completed_reviews(
    db: AsyncSession, contract: Contract, actor: User
) -> list[dict[str, str]]:
    """Reset DONE/RETURNED approvals to PENDING and return what was reset.

    Applies while the contract is DRAFT, IN_REVIEW or APPROVED. An APPROVED contract
    moves back to IN_REVIEW because its approvals no longer cover the current terms.
    """
    if contract.status not in REVIEWABLE_STATUSES:
        return []

    stale_rows = list(
        (
            await db.scalars(
                select(ContractApproval)
                .where(
                    ContractApproval.contract_id == contract.id,
                    ContractApproval.status.in_([ApprovalStatus.DONE, ApprovalStatus.RETURNED]),
                )
                .order_by(ContractApproval.sequence.asc())
            )
        ).all()
    )
    reset_approvals = [
        {
            "approval_id": str(row.id),
            "approver_user_id": str(row.approver_user_id),
            "approver_role": row.approver_role.value,
            "previous_status": row.status.value,
        }
        for row in stale_rows
    ]
    for row in stale_rows:
        row.status = ApprovalStatus.PENDING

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
    return reset_approvals

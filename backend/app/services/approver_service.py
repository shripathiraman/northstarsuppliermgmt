"""Approver assignment and BR-11 no-self-approval enforcement."""

import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload

from app.errors import AppError
from app.models.contract import Contract
from app.models.contract_approval import ContractApproval
from app.models.enums import ApprovalStatus, AssignableApprovalStatus, AuditAction
from app.models.user import User
from app.repositories.contract_repository import get_visible_contract
from app.schemas.contract import ApprovalInput
from app.services.audit_service import record_audit_event


def list_approvers(
    db: Session,
    contract_id: uuid.UUID,
    viewer: User,
) -> list[ContractApproval]:
    """Return ordered approvers for a visible contract."""
    contract = get_visible_contract(db, viewer, contract_id)
    if contract is None:
        raise AppError(404, "CONTRACT_NOT_FOUND", "Contract not found.")
    return sorted(contract.approvals, key=lambda a: a.sequence)


def replace_approvers(
    db: Session,
    contract_id: uuid.UUID,
    approvers: list[ApprovalInput],
    actor: User,
) -> list[ContractApproval]:
    """Replace the approver list for a contract (BR-11 no self-approval, no duplicates)."""
    contract = db.get(Contract, contract_id)
    if contract is None:
        raise AppError(404, "CONTRACT_NOT_FOUND", "Contract not found.")

    seen_users: set[uuid.UUID] = set()
    for item in approvers:
        if item.status not in (
            AssignableApprovalStatus.PENDING,
            AssignableApprovalStatus.IN_REVIEW,
            ApprovalStatus.PENDING,
            ApprovalStatus.IN_REVIEW,
        ):
            raise AppError(
                422,
                "APPROVAL_DECISION_NOT_ALLOWED",
                "Cannot set approval decisions (DONE or RETURNED) during approver assignment.",
                details=[{"field": "approvers", "issue": "only PENDING or IN_REVIEW may be assigned"}],
            )
        if item.approver_user_id == contract.owner_user_id:
            raise AppError(
                422,
                "SELF_APPROVAL_NOT_ALLOWED",
                "The contract owner cannot be assigned as an approver.",
                details=[{"field": "approvers", "issue": "owner cannot approve own contract"}],
            )
        if item.approver_user_id in seen_users:
            raise AppError(
                422,
                "DUPLICATE_APPROVER",
                "The same user cannot be assigned twice to the same contract.",
                details=[{"field": "approvers", "issue": "duplicate approver_user_id"}],
            )
        seen_users.add(item.approver_user_id)

    if seen_users:
        found_ids = set(
            db.scalars(
                select(User.id).where(User.id.in_(seen_users), User.active.is_(True))
            ).all()
        )
        missing = seen_users - found_ids
        if missing:
            raise AppError(
                422,
                "USER_NOT_FOUND",
                "One or more approver user IDs do not exist.",
                details=[{"field": "approver_user_id", "issue": f"unknown user: {uid}"} for uid in missing],
            )

    db.execute(delete(ContractApproval).where(ContractApproval.contract_id == contract_id))
    db.flush()

    new_rows: list[ContractApproval] = []
    for idx, item in enumerate(approvers, start=1):
        new_rows.append(
            ContractApproval(
                contract_id=contract_id,
                approver_user_id=item.approver_user_id,
                approver_role=item.approver_role,
                sequence=item.sequence if item.sequence is not None else idx,
                status=ApprovalStatus(item.status.value),
                due_date=item.due_date,
            )
        )
    db.add_all(new_rows)
    db.flush()

    record_audit_event(
        db,
        entity_type="CONTRACT",
        entity_id=contract_id,
        contract_id=contract_id,
        action=AuditAction.APPROVERS_ASSIGNED,
        actor_user_id=actor.id,
        details={"count": len(new_rows)},
    )
    db.commit()

    return list(
        db.scalars(
            select(ContractApproval)
            .options(joinedload(ContractApproval.approver))
            .where(ContractApproval.contract_id == contract_id)
            .order_by(ContractApproval.sequence.asc())
        ).all()
    )

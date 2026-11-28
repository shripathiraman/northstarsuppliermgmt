"""Approver assignment and BR-11 no-self-approval enforcement."""

import uuid

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, joinedload

from app.errors import AppError
from app.models.contract import Contract
from app.models.contract_approval import ContractApproval
from app.models.contract_version import ContractVersion
from app.models.enums import (
    ApprovalStatus,
    AssignableApprovalStatus,
    AuditAction,
    ContractStatus,
    VersionStatus,
)
from app.models.user import User
from app.repositories.contract_repository import require_visible_contract
from app.schemas.contract import ApprovalInput
from app.services.audit_service import record_audit_event, record_permission_denied


def list_approvers(
    db: Session,
    contract_id: uuid.UUID,
    viewer: User,
) -> list[ContractApproval]:
    """Return ordered approvers for a visible contract."""
    contract = require_visible_contract(
        db, viewer, contract_id, path=f"/api/v1/contracts/{contract_id}/approvers"
    )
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
    if contract.status == ContractStatus.APPROVED:
        contract.status = ContractStatus.IN_REVIEW
        record_audit_event(
            db,
            entity_type="CONTRACT",
            entity_id=contract_id,
            contract_id=contract_id,
            action=AuditAction.CONTRACT_UPDATED,
            actor_user_id=actor.id,
            details={"changed_fields": ["status"]},
        )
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


def _promote_latest_draft_on_full_approval(
    db: Session, contract: Contract, actor: User
) -> None:
    """Promote the latest unsigned DRAFT version to APPROVED when all reviews are DONE."""
    latest_draft = db.scalar(
        select(ContractVersion)
        .where(
            ContractVersion.contract_id == contract.id,
            ContractVersion.version_status == VersionStatus.DRAFT,
            ContractVersion.is_signed.is_(False),
        )
        .order_by(ContractVersion.version_no.desc())
        .limit(1)
    )
    current_approved = db.scalar(
        select(ContractVersion)
        .where(
            ContractVersion.contract_id == contract.id,
            ContractVersion.version_status == VersionStatus.APPROVED,
        )
        .limit(1)
    )

    if latest_draft is not None and (
        current_approved is None or latest_draft.version_no > current_approved.version_no
    ):
        if current_approved is not None:
            db.execute(
                update(ContractVersion)
                .where(
                    ContractVersion.contract_id == contract.id,
                    ContractVersion.version_status == VersionStatus.APPROVED,
                )
                .values(version_status=VersionStatus.SUPERSEDED)
            )
            db.flush()
        latest_draft.version_status = VersionStatus.APPROVED
        record_audit_event(
            db,
            entity_type="CONTRACT_VERSION",
            entity_id=latest_draft.id,
            contract_id=contract.id,
            action=AuditAction.VERSION_APPROVED,
            actor_user_id=actor.id,
            details={
                "version_no": latest_draft.version_no,
                "file_name": latest_draft.file_name,
            },
        )

    if contract.status in (ContractStatus.DRAFT, ContractStatus.IN_REVIEW):
        contract.status = ContractStatus.APPROVED
        record_audit_event(
            db,
            entity_type="CONTRACT",
            entity_id=contract.id,
            contract_id=contract.id,
            action=AuditAction.CONTRACT_UPDATED,
            actor_user_id=actor.id,
            details={"changed_fields": ["status"]},
        )


def submit_decision(
    db: Session,
    *,
    contract_id: uuid.UUID,
    decision: ApprovalStatus,
    note: str | None,
    actor: User,
) -> list[ContractApproval]:
    """Record the signed-in approver's DONE/RETURNED decision and promote version when complete."""
    if decision not in (ApprovalStatus.DONE, ApprovalStatus.RETURNED):
        raise AppError(
            422,
            "VALIDATION_ERROR",
            "Approval decision must be DONE or RETURNED.",
            details=[{"field": "decision", "issue": "must be DONE or RETURNED"}],
        )

    path = f"/api/v1/contracts/{contract_id}/approvers/decision"
    require_visible_contract(db, actor, contract_id, path=path)

    contract = db.scalar(
        select(Contract).where(Contract.id == contract_id).with_for_update()
    )
    if contract is None:
        raise AppError(404, "CONTRACT_NOT_FOUND", "Contract not found.")

    if contract.owner_user_id == actor.id:
        raise AppError(
            422,
            "SELF_APPROVAL_NOT_ALLOWED",
            "The contract owner cannot approve their own contract.",
            details=[{"field": "approver_user_id", "issue": "owner cannot approve own contract"}],
        )

    approvals = list(
        db.scalars(
            select(ContractApproval)
            .where(ContractApproval.contract_id == contract_id)
            .order_by(ContractApproval.sequence.asc())
        ).all()
    )
    my_approval = next((a for a in approvals if a.approver_user_id == actor.id), None)
    if my_approval is None:
        record_permission_denied(
            db,
            actor=actor,
            method="POST",
            path=path,
            status_code=403,
            error_code="FORBIDDEN",
            reason="User is not assigned as an approver on this contract",
            entity_type="CONTRACT",
            entity_id=contract_id,
            contract_id=contract_id,
        )
        raise AppError(403, "FORBIDDEN", "You are not assigned as an approver on this contract.")

    if decision == ApprovalStatus.DONE:
        has_doc = db.scalar(
            select(ContractVersion.id)
            .where(ContractVersion.contract_id == contract_id)
            .limit(1)
        )
        if has_doc is None:
            raise AppError(
                422,
                "NO_DOCUMENT_TO_APPROVE",
                "A document version must be uploaded before approving.",
            )

    my_approval.status = decision
    details: dict[str, str] = {
        "decision": decision.value,
        "approver_role": my_approval.approver_role.value,
    }
    if note and note.strip():
        details["note"] = note.strip()

    record_audit_event(
        db,
        entity_type="CONTRACT_APPROVAL",
        entity_id=my_approval.id,
        contract_id=contract_id,
        action=AuditAction.APPROVAL_DECIDED,
        actor_user_id=actor.id,
        details=details,
    )

    if decision == ApprovalStatus.DONE and all(a.status == ApprovalStatus.DONE for a in approvals):
        _promote_latest_draft_on_full_approval(db, contract, actor)
    elif decision == ApprovalStatus.RETURNED and contract.status == ContractStatus.APPROVED:
        contract.status = ContractStatus.IN_REVIEW
        record_audit_event(
            db,
            entity_type="CONTRACT",
            entity_id=contract_id,
            contract_id=contract_id,
            action=AuditAction.CONTRACT_UPDATED,
            actor_user_id=actor.id,
            details={"changed_fields": ["status"]},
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

"""Approver assignment and BR-11 no-self-approval enforcement."""

import uuid
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.contracts.buckets import business_today
from app.contracts.models import Contract, ContractApproval, ContractVersion
from app.contracts.schemas import ApprovalInput
from app.contracts.service import select_current_version
from app.core.audit import record_audit_event, record_permission_denied
from app.core.concurrency import check_expected_version
from app.core.enums import (
    ApprovalStatus,
    AssignableApprovalStatus,
    AuditAction,
    ContractStatus,
    UserRole,
    VersionStatus,
)
from app.core.exceptions import AppError
from app.notifications import service as notification_service
from app.users.models import User


def _serialize_approval(row: ContractApproval) -> dict[str, Any]:
    """Build an immutable audit snapshot of an approval row."""
    return {
        "approval_id": str(row.id),
        "approver_user_id": str(row.approver_user_id),
        "approver_role": row.approver_role.value,
        "sequence": row.sequence,
        "status": row.status.value,
        "due_date": row.due_date.isoformat() if row.due_date else None,
    }


def _validate_approver_row(
    item: ApprovalInput,
    owner_user_id: uuid.UUID,
    existing: ContractApproval | None,
    seen_users: set[uuid.UUID],
    today: Any,
    notice_deadline: Any,
) -> None:
    """Validate a single approver assignment row before DB user lookup."""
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
    if item.approver_user_id == owner_user_id:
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
    is_decided = existing is not None and existing.status in (
        ApprovalStatus.DONE,
        ApprovalStatus.RETURNED,
    )
    due_changed = existing is None or existing.due_date != item.due_date
    if not is_decided and due_changed and item.due_date is not None:
        if item.due_date < today:
            raise AppError(
                422,
                "INVALID_DUE_DATE",
                "Approver due date cannot be in the past.",
                details=[{"field": "due_date", "issue": "cannot be in the past"}],
            )
        if notice_deadline >= today and item.due_date > notice_deadline:
            raise AppError(
                422,
                "INVALID_DUE_DATE",
                "Approver due date cannot be after the contract notice deadline.",
                details=[{"field": "due_date", "issue": "cannot be after notice deadline"}],
            )


async def _validate_approver_inputs(
    db: AsyncSession,
    contract: Contract,
    approvers: list[ApprovalInput],
    existing_rows: list[ContractApproval] | None = None,
) -> None:
    """Validate statuses, BR-11 no self-approval, role matching, due dates, no duplicates, and active users."""
    today = business_today()
    existing_by_user = {r.approver_user_id: r for r in (existing_rows or [])}
    seen_users: set[uuid.UUID] = set()
    for item in approvers:
        _validate_approver_row(
            item,
            contract.owner_user_id,
            existing_by_user.get(item.approver_user_id),
            seen_users,
            today,
            contract.notice_deadline,
        )
        seen_users.add(item.approver_user_id)

    if not seen_users:
        return

    found_users = list(
        (
            await db.scalars(
                select(User).where(User.id.in_(seen_users), User.active.is_(True))
            )
        ).all()
    )
    users_by_id = {u.id: u for u in found_users}
    missing = seen_users - users_by_id.keys()
    if missing:
        raise AppError(
            422,
            "USER_NOT_FOUND",
            "One or more approver user IDs do not exist.",
            details=[{"field": "approver_user_id", "issue": f"unknown user: {uid}"} for uid in missing],
        )
    for item in approvers:
        user = users_by_id[item.approver_user_id]
        if user.role in (UserRole.ADMIN, UserRole.BUSINESS_OWNER):
            raise AppError(
                422,
                "INVALID_APPROVER_ROLE",
                "Admin and Business Owner accounts cannot be assigned as approvers.",
                details=[{"field": "approvers", "issue": f"role {user.role.value} cannot be an approver"}],
            )
        if user.role.value != item.approver_role.value:
            raise AppError(
                422,
                "APPROVER_ROLE_MISMATCH",
                f"{user.full_name} ({user.role.value}) cannot be assigned to the {item.approver_role.value} slot.",
                details=[{"field": "approvers", "issue": f"expected {item.approver_role.value}, got {user.role.value}"}],
            )


def _update_existing_approval(
    row: ContractApproval,
    item: ApprovalInput,
    sequence: int,
) -> dict[str, Any] | None:
    """Update an existing approval row in place while preserving prior decisions."""
    before = _serialize_approval(row)
    requested_status = ApprovalStatus(item.status.value)
    if (
        row.status in (ApprovalStatus.DONE, ApprovalStatus.RETURNED)
        and row.approver_role == item.approver_role
    ):
        next_status = row.status
    else:
        next_status = requested_status

    if row.approver_role != item.approver_role:
        row.approver_role = item.approver_role
    if row.sequence != sequence:
        row.sequence = sequence
    if row.status != next_status:
        row.status = next_status
    if row.due_date != item.due_date:
        row.due_date = item.due_date

    after = _serialize_approval(row)
    return {"before": before, "after": after} if before != after else None


async def _apply_approver_diff(
    db: AsyncSession,
    contract_id: uuid.UUID,
    existing_rows: list[ContractApproval],
    approvers: list[ApprovalInput],
) -> tuple[list[ContractApproval], dict[str, Any]]:
    """Apply incremental deletes, updates, and inserts and return audit diff details."""
    previous_snapshot = [_serialize_approval(row) for row in existing_rows]
    existing_by_user = {row.approver_user_id: row for row in existing_rows}
    incoming_user_ids = {item.approver_user_id for item in approvers}

    removed: list[dict[str, Any]] = []
    for row in existing_rows:
        if (
            row.approver_user_id not in incoming_user_ids
            and row.status in (ApprovalStatus.DONE, ApprovalStatus.RETURNED)
        ):
            raise AppError(
                409,
                "DECIDED_APPROVER_LOCKED",
                "An approver who has already decided cannot be removed.",
                details=[{"field": "approvers", "issue": f"{row.approver_user_id} has decided"}],
            )
    for row in existing_rows:
        if row.approver_user_id not in incoming_user_ids:
            removed.append(_serialize_approval(row))
            await db.delete(row)
    if removed:
        await db.flush()

    updated: list[dict[str, Any]] = []
    added_rows: list[ContractApproval] = []
    final_rows: list[ContractApproval] = []

    for idx, item in enumerate(approvers, start=1):
        seq = item.sequence if item.sequence is not None else idx
        existing = existing_by_user.get(item.approver_user_id)
        if existing is not None:
            change = _update_existing_approval(existing, item, seq)
            if change is not None:
                updated.append(change)
            final_rows.append(existing)
        else:
            new_row = ContractApproval(
                contract_id=contract_id,
                approver_user_id=item.approver_user_id,
                approver_role=item.approver_role,
                sequence=seq,
                status=ApprovalStatus(item.status.value),
                due_date=item.due_date,
            )
            db.add(new_row)
            added_rows.append(new_row)
            final_rows.append(new_row)

    await db.flush()

    details = {
        "count": len(final_rows),
        "previous": previous_snapshot,
        "current": [
            _serialize_approval(row) for row in sorted(final_rows, key=lambda r: r.sequence)
        ],
        "added": [_serialize_approval(row) for row in added_rows],
        "removed": removed,
        "updated": updated,
    }
    return final_rows, details


async def replace_approvers(
    db: AsyncSession,
    contract_id: uuid.UUID,
    approvers: list[ApprovalInput],
    actor: User,
    *,
    expected_version: int | None = None,
    commit: bool = True,
) -> list[ContractApproval]:
    """Diff-update the approver list while preserving existing decisions and full audit history."""
    contract = await db.scalar(
        select(Contract).where(Contract.id == contract_id).with_for_update()
    )
    if contract is None:
        raise AppError(404, "CONTRACT_NOT_FOUND", "Contract not found.")

    check_expected_version(
        contract.version,
        expected_version,
        entity_label="Contract",
        error_code="STALE_CONTRACT_VERSION",
    )

    if contract.status in (
        ContractStatus.SIGNED,
        ContractStatus.ACTIVE,
        ContractStatus.TERMINATED,
    ):
        raise AppError(
            422,
            "APPROVALS_LOCKED",
            f"Approvers cannot be modified when contract status is {contract.status.value}.",
            details=[{"field": "approvers", "issue": f"contract is {contract.status.value}"}],
        )

    existing_rows = list(
        (
            await db.scalars(
                select(ContractApproval)
                .where(ContractApproval.contract_id == contract_id)
                .order_by(ContractApproval.sequence.asc())
            )
        ).all()
    )
    await _validate_approver_inputs(db, contract, approvers, existing_rows)
    final_rows, diff_details = await _apply_approver_diff(
        db, contract_id, existing_rows, approvers
    )

    status_changed = False
    all_done = bool(final_rows) and all(r.status == ApprovalStatus.DONE for r in final_rows)
    if contract.status == ContractStatus.APPROVED and not all_done:
        contract.status = ContractStatus.IN_REVIEW
        status_changed = True
        record_audit_event(
            db,
            entity_type="CONTRACT",
            entity_id=contract_id,
            contract_id=contract_id,
            action=AuditAction.CONTRACT_UPDATED,
            actor_user_id=actor.id,
            details={"changed_fields": ["status"]},
        )

    if diff_details["added"] or diff_details["removed"] or diff_details["updated"] or status_changed:
        contract.version += 1

    added_ids = {uuid.UUID(a["approver_user_id"]) for a in diff_details["added"]}
    await notification_service.notify_approvers_assigned(
        db, contract, [r for r in final_rows if r.approver_user_id in added_ids]
    )

    record_audit_event(
        db,
        entity_type="CONTRACT",
        entity_id=contract_id,
        contract_id=contract_id,
        action=AuditAction.APPROVERS_ASSIGNED,
        actor_user_id=actor.id,
        details=diff_details,
    )
    await db.flush()
    if commit:
        await db.commit()

    return list(
        (
            await db.scalars(
                select(ContractApproval)
                .options(joinedload(ContractApproval.approver))
                .where(ContractApproval.contract_id == contract_id)
                .order_by(ContractApproval.sequence.asc())
            )
        ).all()
    )


async def _promote_latest_draft_on_full_approval(
    db: AsyncSession, contract: Contract, actor: User
) -> None:
    """Promote the latest unsigned DRAFT version to APPROVED when all reviews are DONE."""
    latest_draft = await db.scalar(
        select(ContractVersion)
        .where(
            ContractVersion.contract_id == contract.id,
            ContractVersion.version_status == VersionStatus.DRAFT,
            ContractVersion.is_signed.is_(False),
        )
        .order_by(ContractVersion.version_no.desc())
        .limit(1)
    )
    current_approved = await db.scalar(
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
            await db.execute(
                update(ContractVersion)
                .where(
                    ContractVersion.contract_id == contract.id,
                    ContractVersion.version_status == VersionStatus.APPROVED,
                )
                .values(version_status=VersionStatus.SUPERSEDED)
            )
            await db.flush()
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


async def _build_decision_details(
    db: AsyncSession,
    contract_id: uuid.UUID,
    my_approval: ContractApproval,
    decision: ApprovalStatus,
    previous_status: ApprovalStatus,
    note: str | None,
) -> dict[str, Any]:
    """Assemble audit details including prior status, current document version, and note."""
    versions = list(
        (
            await db.scalars(
                select(ContractVersion).where(ContractVersion.contract_id == contract_id)
            )
        ).all()
    )
    current_ver, _ = select_current_version(versions)
    details: dict[str, Any] = {
        "decision": decision.value,
        "previous_status": previous_status.value,
        "approver_role": my_approval.approver_role.value,
    }
    if current_ver is not None:
        details["version_id"] = str(current_ver.id)
        details["version_no"] = current_ver.version_no
    if note and note.strip():
        details["note"] = note.strip()
    return details


async def _check_expected_document_version(
    db: AsyncSession,
    contract_id: uuid.UUID,
    expected_version_id: uuid.UUID | None,
) -> list[ContractVersion]:
    """Load contract versions and verify expected_version_id matches the current reviewable version."""
    versions = list(
        (
            await db.scalars(
                select(ContractVersion).where(ContractVersion.contract_id == contract_id)
            )
        ).all()
    )
    if expected_version_id is not None:
        unsigned_versions = [v for v in versions if not v.is_signed]
        review_target = (
            max(unsigned_versions, key=lambda v: v.version_no)
            if unsigned_versions
            else select_current_version(versions)[0]
        )
        if review_target is None or review_target.id != expected_version_id:
            raise AppError(
                409,
                "DOCUMENT_CHANGED",
                "The contract document changed since you opened it. Reload and review the latest version before deciding.",
                details=[
                    {
                        "field": "expected_version_id",
                        "issue": f"expected {expected_version_id}, current is {review_target.id if review_target else None}",
                    }
                ],
            )
    return versions


async def _apply_returned_decision(
    db: AsyncSession,
    contract: Contract,
    my_approval: ContractApproval,
    actor: User,
    note: str | None,
) -> None:
    """Move an APPROVED contract back to IN_REVIEW and notify the owner (AC-12.2)."""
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
    await notification_service.notify_contract_returned(db, contract, my_approval, actor, note)


def _validate_decision_input(decision: ApprovalStatus) -> None:
    if decision not in (ApprovalStatus.DONE, ApprovalStatus.RETURNED):
        raise AppError(
            422,
            "VALIDATION_ERROR",
            "Approval decision must be DONE or RETURNED.",
            details=[{"field": "decision", "issue": "must be DONE or RETURNED"}],
        )


async def submit_decision(
    db: AsyncSession,
    *,
    contract_id: uuid.UUID,
    decision: ApprovalStatus,
    note: str | None,
    actor: User,
    expected_version: int | None = None,
    expected_version_id: uuid.UUID | None = None,
    commit: bool = True,
) -> list[ContractApproval]:
    """Record the signed-in approver's DONE/RETURNED decision and promote version when complete."""
    _validate_decision_input(decision)

    path = f"/api/v1/contracts/{contract_id}/approvers/decision"
    contract = await db.scalar(
        select(Contract).where(Contract.id == contract_id).with_for_update()
    )
    if contract is None:
        raise AppError(404, "CONTRACT_NOT_FOUND", "Contract not found.")

    check_expected_version(
        contract.version,
        expected_version,
        entity_label="Contract",
        error_code="STALE_CONTRACT_VERSION",
        required=False,
    )

    if contract.owner_user_id == actor.id:
        raise AppError(
            422,
            "SELF_APPROVAL_NOT_ALLOWED",
            "The contract owner cannot approve their own contract.",
            details=[{"field": "approver_user_id", "issue": "owner cannot approve own contract"}],
        )

    approvals = list(
        (
            await db.scalars(
                select(ContractApproval)
                .where(ContractApproval.contract_id == contract_id)
                .order_by(ContractApproval.sequence.asc())
            )
        ).all()
    )
    my_approval = next((a for a in approvals if a.approver_user_id == actor.id), None)
    if my_approval is None:
        await record_permission_denied(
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

    if decision == ApprovalStatus.RETURNED and (note is None or not note.strip()):
        raise AppError(
            422,
            "RETURN_REASON_REQUIRED",
            "A reason is required when returning a contract.",
            details=[{"field": "note", "issue": "required when decision is RETURNED"}],
        )

    versions = await _check_expected_document_version(db, contract_id, expected_version_id)

    if decision == ApprovalStatus.DONE and not versions:
        raise AppError(
            422,
            "NO_DOCUMENT_TO_APPROVE",
            "A document version must be uploaded before approving.",
        )

    # Guard against duplicate repeat approvals (Q63/Q64) when status already matches
    if my_approval.status != decision:
        previous_status = my_approval.status
        my_approval.status = decision
        contract.version += 1
        details = await _build_decision_details(
            db, contract_id, my_approval, decision, previous_status, note
        )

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
            await _promote_latest_draft_on_full_approval(db, contract, actor)
        elif decision == ApprovalStatus.RETURNED:
            await _apply_returned_decision(db, contract, my_approval, actor, note)

        await db.flush()
        if commit:
            await db.commit()

    return list(
        (
            await db.scalars(
                select(ContractApproval)
                .options(joinedload(ContractApproval.approver))
                .where(ContractApproval.contract_id == contract_id)
                .order_by(ContractApproval.sequence.asc())
            )
        ).all()
    )

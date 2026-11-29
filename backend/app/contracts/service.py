"""Contract registration, update, and detail assembly."""

import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.auth.schemas import UserSummary
from app.contracts.buckets import business_today, compute_contract_bucket
from app.contracts.models import Contract, ContractApproval, ContractVersion
from app.contracts.repository import get_visible_contract, visibility_predicate
from app.contracts.reviews import reset_completed_reviews
from app.contracts.schemas import (
    ActivityEventOut,
    ApprovalOut,
    ContractCreate,
    ContractDetailOut,
    ContractUpdate,
    ContractVersionOut,
    NextActionOut,
)
from app.core.audit import (
    AuditEvent,
    format_activity_label,
    record_audit_event,
    record_permission_denied,
)
from app.core.concurrency import check_expected_version
from app.core.enums import (
    ApprovalStatus,
    AuditAction,
    ContractStatus,
    SupplierStatus,
    UserRole,
    VersionStatus,
)
from app.core.exceptions import AppError
from app.notifications import service as notification_service
from app.suppliers.models import Supplier
from app.suppliers.schemas import SupplierOut
from app.users.models import User


async def _next_contract_ref(db: AsyncSession, year: int) -> str:
    stmt = text(
        """
        INSERT INTO northstar.contract_ref_counters (year, last_seq)
        VALUES (:year, 1)
        ON CONFLICT (year) DO UPDATE
        SET last_seq = northstar.contract_ref_counters.last_seq + 1
        RETURNING last_seq
        """
    )
    seq_val = (await db.execute(stmt, {"year": year})).scalar_one()
    return f"NS-{year}-{int(seq_val):04d}"


_ALLOWED_STATUS_TRANSITIONS: dict[ContractStatus, set[ContractStatus]] = {
    ContractStatus.DRAFT: {
        ContractStatus.DRAFT,
        ContractStatus.IN_REVIEW,
        ContractStatus.APPROVED,
        ContractStatus.TERMINATED,
    },
    ContractStatus.IN_REVIEW: {
        ContractStatus.DRAFT,
        ContractStatus.IN_REVIEW,
        ContractStatus.APPROVED,
        ContractStatus.TERMINATED,
    },
    ContractStatus.APPROVED: {
        ContractStatus.APPROVED,
        ContractStatus.IN_REVIEW,
        ContractStatus.SIGNED,
        ContractStatus.ACTIVE,
        ContractStatus.TERMINATED,
    },
    ContractStatus.SIGNED: {
        ContractStatus.SIGNED,
        ContractStatus.ACTIVE,
        ContractStatus.TERMINATED,
    },
    ContractStatus.ACTIVE: {
        ContractStatus.ACTIVE,
        ContractStatus.TERMINATED,
    },
    ContractStatus.TERMINATED: {
        ContractStatus.TERMINATED,
    },
}


def _validate_dates(
    start_date: date,
    expiry_date: date,
    notice_period_days: int,
    effective_date: date | None = None,
) -> None:
    if expiry_date <= start_date:
        raise AppError(
            422,
            "INVALID_DATE_RANGE",
            "Expiry date must be after start date.",
            details=[{"field": "expiry_date", "issue": "Expiry date must be after start date."}],
        )
    if effective_date is not None and effective_date >= expiry_date:
        raise AppError(
            422,
            "INVALID_EFFECTIVE_DATE",
            "Effective date must be before expiry date.",
            details=[{"field": "effective_date", "issue": "Effective date must be before expiry date."}],
        )
    notice_deadline = expiry_date - timedelta(days=notice_period_days)
    if notice_deadline < start_date:
        raise AppError(
            422,
            "NOTICE_BEFORE_START",
            "Calculated notice deadline cannot be before start date.",
            details=[
                {
                    "field": "notice_period_days",
                    "issue": "Calculated notice deadline cannot be before start date.",
                }
            ],
        )


async def _require_completed_reviews_and_approved_version(
    db: AsyncSession, contract_id: uuid.UUID
) -> None:
    approvals = list(
        (
            await db.scalars(
                select(ContractApproval).where(ContractApproval.contract_id == contract_id)
            )
        ).all()
    )
    if not approvals or any(a.status != ApprovalStatus.DONE for a in approvals):
        raise AppError(
            422,
            "REVIEWS_INCOMPLETE",
            "All assigned reviews must be completed (DONE) before setting this status.",
            details=[{"field": "status", "issue": "completed reviews required"}],
        )

    has_approved = await db.scalar(
        select(ContractVersion.id)
        .where(
            ContractVersion.contract_id == contract_id,
            ContractVersion.version_status == VersionStatus.APPROVED,
        )
        .limit(1)
    )
    if has_approved is None:
        raise AppError(
            422,
            "APPROVED_VERSION_REQUIRED",
            "An approved document version is required before setting this status.",
            details=[{"field": "status", "issue": "approved version required"}],
        )


async def _require_signed_copy_and_effective_date(
    db: AsyncSession,
    contract_id: uuid.UUID,
    target_status: ContractStatus,
    target_effective: date | None,
    today: date,
) -> None:
    has_signed = await db.scalar(
        select(ContractVersion.id)
        .where(
            ContractVersion.contract_id == contract_id,
            ContractVersion.is_signed.is_(True),
        )
        .limit(1)
    )
    if has_signed is None:
        raise AppError(
            422,
            "SIGNED_COPY_REQUIRED",
            "A signed copy must be uploaded before setting status to SIGNED or ACTIVE.",
            details=[{"field": "status", "issue": "signed copy required"}],
        )
    if target_effective is None:
        raise AppError(
            422,
            "EFFECTIVE_DATE_REQUIRED",
            "An effective date is required before setting status to SIGNED or ACTIVE.",
            details=[{"field": "effective_date", "issue": "effective date required"}],
        )
    if target_status == ContractStatus.ACTIVE and target_effective > today:
        raise AppError(
            422,
            "EFFECTIVE_DATE_IN_FUTURE",
            "Contract cannot become ACTIVE before its effective date.",
            details=[{"field": "effective_date", "issue": "effective date is in the future"}],
        )


async def _validate_status_transition(
    db: AsyncSession,
    contract: Contract,
    updates: dict,
    today: date,
) -> None:
    target_status = updates.get("status", contract.status)
    target_effective = updates.get("effective_date", contract.effective_date)
    status_changed = "status" in updates and target_status != contract.status
    effective_changed = "effective_date" in updates and target_effective != contract.effective_date

    if not status_changed and not (
        effective_changed and target_status in (ContractStatus.SIGNED, ContractStatus.ACTIVE)
    ):
        return

    if (
        status_changed
        and contract.status in (ContractStatus.ACTIVE, ContractStatus.TERMINATED)
        and target_status not in _ALLOWED_STATUS_TRANSITIONS[contract.status]
    ):
        raise AppError(
            422,
            "INVALID_STATUS_TRANSITION",
            f"Cannot transition contract status from {contract.status.value} to {target_status.value}.",
            details=[{"field": "status", "issue": "invalid status transition"}],
        )

    if target_status in (ContractStatus.APPROVED, ContractStatus.SIGNED, ContractStatus.ACTIVE):
        await _require_completed_reviews_and_approved_version(db, contract.id)
    if target_status in (ContractStatus.SIGNED, ContractStatus.ACTIVE):
        await _require_signed_copy_and_effective_date(
            db, contract.id, target_status, target_effective, today
        )

    if status_changed and target_status not in _ALLOWED_STATUS_TRANSITIONS[contract.status]:
        raise AppError(
            422,
            "INVALID_STATUS_TRANSITION",
            f"Cannot transition contract status from {contract.status.value} to {target_status.value}.",
            details=[{"field": "status", "issue": "invalid status transition"}],
        )


async def _require_user(db: AsyncSession, user_id: uuid.UUID, code: str, field: str) -> User:
    user = await db.get(User, user_id)
    if user is None or not user.active:
        raise AppError(
            422,
            code,
            f"Referenced user ({field}) was not found.",
            details=[{"field": field, "issue": "unknown or inactive user"}],
        )
    return user


def select_current_version(versions: list[ContractVersion]) -> tuple[ContractVersion | None, bool]:
    """Apply BR-9: latest APPROVED version, else latest DRAFT."""
    approved = [v for v in versions if v.version_status == VersionStatus.APPROVED]
    if approved:
        latest = max(approved, key=lambda v: v.version_no)
        return latest, True
    drafts = [v for v in versions if v.version_status == VersionStatus.DRAFT]
    if drafts:
        latest = max(drafts, key=lambda v: v.version_no)
        return latest, False
    return None, False


def build_contract_detail(contract: Contract, viewer: User, today: date) -> ContractDetailOut:
    """Serialize a Contract ORM object into ContractDetailOut."""
    bucket, days_to_notice, is_expired = compute_contract_bucket(
        contract.status,
        contract.expiry_date,
        contract.notice_deadline,
        today,
    )
    awaiting_me = contract.status == ContractStatus.IN_REVIEW and any(
        a.approver_user_id == viewer.id and a.status.value in ("PENDING", "IN_REVIEW")
        for a in contract.approvals
    )

    next_action = None
    if contract.next_action_text or contract.next_action_owner or contract.next_action_due:
        next_action = NextActionOut(
            text=contract.next_action_text or "",
            owner=(
                UserSummary.model_validate(contract.next_action_owner)
                if contract.next_action_owner
                else None
            ),
            due_date=contract.next_action_due,
        )

    current_ver, current_is_approved = select_current_version(contract.versions)
    current_ver_out = ContractVersionOut.model_validate(current_ver) if current_ver else None
    latest_ver = max(contract.versions, key=lambda v: v.version_no) if contract.versions else None
    latest_ver_out = ContractVersionOut.model_validate(latest_ver) if latest_ver else None
    signed_versions = [v for v in contract.versions if v.is_signed]
    latest_signed = max(signed_versions, key=lambda v: v.version_no) if signed_versions else None
    signed_ver_out = ContractVersionOut.model_validate(latest_signed) if latest_signed else None

    return ContractDetailOut(
        id=contract.id,
        contract_ref=contract.contract_ref,
        title=contract.title,
        supplier_name=contract.supplier.name,
        notice_deadline=contract.notice_deadline,
        days_to_notice=days_to_notice,
        bucket=bucket,
        awaiting_me=awaiting_me,
        status=contract.status,
        confidential=contract.confidential,
        supplier=SupplierOut.model_validate(contract.supplier),
        owner=UserSummary.model_validate(contract.owner),
        contract_type=contract.contract_type,
        start_date=contract.start_date,
        effective_date=contract.effective_date,
        expiry_date=contract.expiry_date,
        notice_period_days=contract.notice_period_days,
        is_expired=is_expired,
        value=float(contract.value) if contract.value is not None else None,
        currency=contract.currency,
        category=contract.category,
        source_reference=contract.source_reference,
        next_action=next_action,
        current_version=current_ver_out,
        latest_version=latest_ver_out,
        current_version_is_approved=current_is_approved,
        has_signed_copy=latest_signed is not None,
        signed_version=signed_ver_out,
        approvals=[
            ApprovalOut.model_validate(a)
            for a in sorted(contract.approvals, key=lambda item: item.sequence)
        ],
        version=contract.version,
        setup_incomplete=(
            contract.status in (ContractStatus.DRAFT, ContractStatus.IN_REVIEW)
            and (not contract.versions or not contract.approvals)
        ),
    )


async def create_contract(
    db: AsyncSession,
    payload: ContractCreate,
    actor: User,
    *,
    commit: bool = True,
) -> ContractDetailOut:
    """Register a new contract, calculate notice_deadline, and record audit event."""
    if payload.status not in (ContractStatus.DRAFT, ContractStatus.IN_REVIEW):
        raise AppError(
            422,
            "INVALID_STATUS_TRANSITION",
            "New contracts must start in DRAFT or IN_REVIEW status.",
            details=[{"field": "status", "issue": "must be DRAFT or IN_REVIEW on creation"}],
        )

    _validate_dates(
        payload.start_date,
        payload.expiry_date,
        payload.notice_period_days,
        payload.effective_date,
    )

    supplier = await db.get(Supplier, payload.supplier_id)
    if supplier is None:
        raise AppError(
            422,
            "SUPPLIER_NOT_FOUND",
            "Supplier does not exist.",
            details=[{"field": "supplier_id", "issue": "not found"}],
        )
    if supplier.status != SupplierStatus.ACTIVE:
        raise AppError(
            422,
            "SUPPLIER_INACTIVE",
            "Cannot create a contract for an inactive supplier.",
            details=[{"field": "supplier_id", "issue": "supplier is INACTIVE"}],
        )

    await _require_user(db, payload.owner_user_id, "OWNER_NOT_FOUND", "owner_user_id")
    if payload.next_action_owner_id is not None:
        await _require_user(
            db, payload.next_action_owner_id, "USER_NOT_FOUND", "next_action_owner_id"
        )

    today = business_today()
    contract = Contract(
        contract_ref=await _next_contract_ref(db, today.year),
        title=payload.title.strip(),
        supplier_id=supplier.id,
        owner_user_id=payload.owner_user_id,
        contract_type=payload.contract_type,
        status=payload.status,
        start_date=payload.start_date,
        effective_date=payload.effective_date,
        expiry_date=payload.expiry_date,
        notice_period_days=payload.notice_period_days,
        value=Decimal(str(payload.value)) if payload.value is not None else None,
        currency=payload.currency,
        next_action_text=payload.next_action_text,
        next_action_owner_id=payload.next_action_owner_id,
        next_action_due=payload.next_action_due,
        category=payload.category,
        source_reference=payload.source_reference,
        confidential=payload.confidential,
        created_by_user_id=actor.id,
    )
    db.add(contract)
    await db.flush()

    record_audit_event(
        db,
        entity_type="CONTRACT",
        entity_id=contract.id,
        contract_id=contract.id,
        action=AuditAction.CONTRACT_CREATED,
        actor_user_id=actor.id,
        details={
            "contract_ref": contract.contract_ref,
            "title": contract.title,
            "confidential": contract.confidential,
            "duplicate_acknowledged": payload.duplicate_acknowledged,
        },
    )
    await db.flush()
    if commit:
        await db.commit()

    loaded = await get_visible_contract(db, actor, contract.id)
    if loaded is None:
        raise AppError(404, "CONTRACT_NOT_FOUND", "Contract not found.")
    return build_contract_detail(loaded, actor, today)


# Decision A (29 Nov 2026): once a contract is approved, dates and commercial terms change
# only through an amendment. effective_date stays editable because SIGNED/ACTIVE need it.
LOCKED_AFTER_APPROVAL_STATUSES = frozenset(
    {
        ContractStatus.APPROVED,
        ContractStatus.SIGNED,
        ContractStatus.ACTIVE,
        ContractStatus.TERMINATED,
    }
)
EDITABLE_AFTER_APPROVAL = frozenset(
    {
        "title",
        "next_action_text",
        "next_action_owner_id",
        "next_action_due",
        "owner_user_id",
        "category",
        "source_reference",
        "confidential",
        "status",
        "effective_date",
    }
)
# Changing any of these while DRAFT/IN_REVIEW invalidates completed reviews.
REVIEW_RESET_FIELDS = frozenset(
    {"start_date", "effective_date", "expiry_date", "notice_period_days", "value", "currency"}
)


def _normalise_update_value(field: str, val):
    if field == "title" and val is not None:
        return val.strip()
    if field == "value" and val is not None:
        return Decimal(str(val))
    return val


def _effective_changes(contract: Contract, updates: dict) -> set[str]:
    """Fields whose requested value differs from what is stored."""
    return {
        field
        for field, val in updates.items()
        if getattr(contract, field) != _normalise_update_value(field, val)
    }


async def _enforce_edit_rules(
    db: AsyncSession, contract: Contract, changed: set[str], updates: dict, actor: User
) -> None:
    """Apply decisions A and B plus BR-11 before any field is written."""
    if contract.status in LOCKED_AFTER_APPROVAL_STATUSES:
        blocked = sorted(changed - EDITABLE_AFTER_APPROVAL)
        if blocked:
            raise AppError(
                422,
                "AMENDMENT_REQUIRED",
                "This contract is approved. Dates and commercial terms change through an amendment.",
                details=[{"field": f, "issue": "locked after approval"} for f in blocked],
            )

    if (
        "confidential" in changed
        and contract.confidential
        and updates.get("confidential") is False
        and actor.role != UserRole.ADMIN
    ):
        await record_permission_denied(
            db,
            actor=actor,
            method="PATCH",
            path=f"/api/v1/contracts/{contract.id}",
            status_code=403,
            error_code="CONFIDENTIAL_UNSET_ADMIN_ONLY",
            reason="Only an Admin can remove the confidential flag",
            entity_type="CONTRACT",
            entity_id=contract.id,
            contract_id=contract.id,
        )
        raise AppError(
            403,
            "CONFIDENTIAL_UNSET_ADMIN_ONLY",
            "Only an Admin can remove the confidential flag.",
            details=[{"field": "confidential", "issue": "admin only"}],
        )

    if "owner_user_id" in changed:
        is_approver = await db.scalar(
            select(ContractApproval.id).where(
                ContractApproval.contract_id == contract.id,
                ContractApproval.approver_user_id == updates["owner_user_id"],
            )
        )
        if is_approver is not None:
            raise AppError(
                422,
                "SELF_APPROVAL_NOT_ALLOWED",
                "The new owner is an approver on this contract. Remove them as approver first.",
                details=[{"field": "owner_user_id", "issue": "owner cannot approve own contract"}],
            )


async def _require_referenced_users(db: AsyncSession, updates: dict) -> None:
    if updates.get("owner_user_id") is not None:
        await _require_user(db, updates["owner_user_id"], "OWNER_NOT_FOUND", "owner_user_id")
    if updates.get("next_action_owner_id") is not None:
        await _require_user(
            db, updates["next_action_owner_id"], "USER_NOT_FOUND", "next_action_owner_id"
        )


def _apply_contract_updates(contract: Contract, updates: dict) -> list[str]:
    changed_fields: list[str] = []
    for field, raw in updates.items():
        val = _normalise_update_value(field, raw)
        if getattr(contract, field) != val:
            setattr(contract, field, val)
            changed_fields.append(field)
    return changed_fields


async def update_contract(
    db: AsyncSession,
    contract_id: uuid.UUID,
    payload: ContractUpdate,
    actor: User,
    *,
    expected_version: int | None = None,
    commit: bool = True,
) -> ContractDetailOut:
    """Partially update a contract; notice_deadline is recalculated by PostgreSQL."""
    contract = await db.scalar(
        select(Contract)
        .where(Contract.id == contract_id, visibility_predicate(actor))
        .with_for_update()
    )
    if contract is None:
        raise AppError(404, "CONTRACT_NOT_FOUND", "Contract not found.")

    check_expected_version(
        contract.version,
        expected_version,
        entity_label="Contract",
        error_code="STALE_CONTRACT_VERSION",
    )

    today = business_today()
    updates = payload.model_dump(exclude_unset=True)
    if updates:
        status_before = contract.status
        await _enforce_edit_rules(
            db, contract, _effective_changes(contract, updates), updates, actor
        )
        await _require_referenced_users(db, updates)

        _validate_dates(
            updates.get("start_date", contract.start_date),
            updates.get("expiry_date", contract.expiry_date),
            updates.get("notice_period_days", contract.notice_period_days),
            updates.get("effective_date", contract.effective_date),
        )
        await _validate_status_transition(db, contract, updates, today)
        changed_fields = _apply_contract_updates(contract, updates)
        reset_approvals: list[dict[str, str]] = []
        if status_before in (ContractStatus.DRAFT, ContractStatus.IN_REVIEW) and (
            REVIEW_RESET_FIELDS.intersection(changed_fields)
        ):
            reset_approvals = await reset_completed_reviews(db, contract, actor)
        if changed_fields:
            contract.version += 1
            audit_details: dict = {"changed_fields": changed_fields}
            if "confidential" in changed_fields:
                audit_details["confidential"] = contract.confidential
            if reset_approvals:
                audit_details["reset_approvals"] = reset_approvals
            record_audit_event(
                db,
                entity_type="CONTRACT",
                entity_id=contract.id,
                contract_id=contract.id,
                action=AuditAction.CONTRACT_UPDATED,
                actor_user_id=actor.id,
                details=audit_details,
            )
        await db.flush()
        if commit:
            await db.commit()
        db.expire(contract)

    loaded = await get_visible_contract(db, actor, contract_id)
    if loaded is None:
        raise AppError(404, "CONTRACT_NOT_FOUND", "Contract not found.")
    return build_contract_detail(loaded, actor, today)


async def submit_for_review(
    db: AsyncSession,
    contract_id: uuid.UUID,
    actor: User,
    *,
    expected_version: int | None = None,
    commit: bool = True,
) -> ContractDetailOut:
    """Transition a DRAFT contract to IN_REVIEW once a document and approvers exist."""
    today = business_today()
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

    if contract.status != ContractStatus.DRAFT:
        raise AppError(
            409,
            "INVALID_STATUS",
            f"Only DRAFT contracts can be submitted for review (current status: {contract.status.value}).",
        )

    has_version = await db.scalar(
        select(ContractVersion.id).where(ContractVersion.contract_id == contract_id).limit(1)
    )
    approvals = list(
        (
            await db.scalars(
                select(ContractApproval).where(ContractApproval.contract_id == contract_id)
            )
        ).all()
    )
    if has_version is None or not approvals:
        raise AppError(
            422,
            "SUBMIT_REQUIRES_DOC_AND_APPROVERS",
            "Upload a document and assign at least one approver before submitting for review.",
        )

    contract.status = ContractStatus.IN_REVIEW
    contract.version += 1

    record_audit_event(
        db,
        entity_type="CONTRACT",
        entity_id=contract.id,
        contract_id=contract.id,
        action=AuditAction.CONTRACT_UPDATED,
        actor_user_id=actor.id,
        details={"changed_fields": ["status"], "from": "DRAFT", "to": "IN_REVIEW"},
    )

    pending_approvals = [
        a for a in approvals if a.status in (ApprovalStatus.PENDING, ApprovalStatus.IN_REVIEW)
    ]
    if pending_approvals:
        await notification_service.notify_approvers_assigned(db, contract, pending_approvals)

    await db.flush()
    if commit:
        await db.commit()
    db.expire(contract)

    loaded = await get_visible_contract(db, actor, contract_id)
    if loaded is None:
        raise AppError(404, "CONTRACT_NOT_FOUND", "Contract not found.")
    return build_contract_detail(loaded, actor, today)


async def list_contract_activity(
    db: AsyncSession,
    contract_id: uuid.UUID,
    *,
    limit: int = 10,
) -> list[ActivityEventOut]:
    """Return newest audit events for a visible contract."""
    events = list(
        (
            await db.scalars(
                select(AuditEvent)
                .options(joinedload(AuditEvent.actor))
                .where(AuditEvent.contract_id == contract_id)
                .order_by(AuditEvent.occurred_at.desc())
                .limit(limit)
            )
        ).all()
    )
    return [
        ActivityEventOut(
            id=ev.id,
            action=ev.action.value,
            label=format_activity_label(ev),
            actor=UserSummary.model_validate(ev.actor),
            occurred_at=ev.occurred_at,
        )
        for ev in events
    ]

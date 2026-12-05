"""Business logic for the unified ReviewCycle workflow (CC-06).

Covers:
  - Required reviewer role evaluation (LEGAL always; FINANCE > threshold; SECURITY for IT/Cloud/Software)
  - Entry-gate readiness checks & explicit submit (OPEN -> IN_REVIEW)
  - Sequential step progression (step 1 IN_REVIEW -> next step advances on APPROVE)
  - Deterministic "What changed" diff & key-terms card for reviewer screen
  - Reviewer decisions (APPROVE / RETURN / REJECT) + Admin approval block (403)
  - Audited step delegation
  - Return & resubmit loop with selective re-review matrix
  - Completion paths (version APPROVED; initial signed -> ACTIVE; amendment terms apply; renewal outcome + notice proof)
  - Due review cycles query (GET /review-cycles/due)
"""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.buckets import business_today
from app.contracts.models import Contract, ContractVersion
from app.core.audit import audit_client_var, record_audit_event, record_permission_denied
from app.core.concurrency import check_expected_version
from app.core.enums import (
    ApproverRole,
    AuditAction,
    ContractStatus,
    RenewalDecision,
    ReviewCyclePurpose,
    ReviewCycleStatus,
    ReviewStepDecision,
    ReviewStepStatus,
    SupplierStatus,
    UserRole,
    VersionStatus,
)
from app.core.exceptions import AppError
from app.notifications import service as notification_service
from app.reviews import repository
from app.reviews.config import (
    ROLE_CHECKLISTS,
    SECURITY_TRIGGER_CATEGORIES,
    get_review_settings,
)
from app.reviews.models import ReviewCycle, ReviewRoundEvent, ReviewStep
from app.reviews.schemas import (
    ChecklistItemOut,
    DiffLineOut,
    DueReviewItemOut,
    KeyTermsCardOut,
    ReadinessOut,
    RenewalOutcomeRequest,
    ReviewCycleCreate,
    ReviewCycleOut,
    ReviewCycleResubmitRequest,
    ReviewNoticeRequest,
    ReviewRoundEventOut,
    ReviewStepDecisionRequest,
    ReviewStepDelegateRequest,
    ReviewStepIn,
    ReviewStepOut,
    ReviewViewOut,
)
from app.suppliers.models import Supplier
from app.users.models import User

_TERMINAL_CYCLE_STATUSES = frozenset(
    {ReviewCycleStatus.APPROVED, ReviewCycleStatus.REJECTED}
)
_ACTIVE_CYCLE_ELIGIBLE_AMEND_RENEW = frozenset(
    {ContractStatus.APPROVED, ContractStatus.SIGNED, ContractStatus.ACTIVE}
)


async def _reload_cycle(db: AsyncSession, cycle_id: uuid.UUID) -> ReviewCycle:
    loaded = await repository.get_cycle_by_id(db, cycle_id)
    if loaded is None:
        raise AppError(404, "REVIEW_CYCLE_NOT_FOUND", "Review cycle not found.")
    return loaded


async def _lock_cycle(db: AsyncSession, cycle_id: uuid.UUID) -> ReviewCycle:
    locked = await repository.get_cycle_by_id(db, cycle_id, for_update=True)
    if locked is None:
        raise AppError(404, "REVIEW_CYCLE_NOT_FOUND", "Review cycle not found.")
    return locked


# ---------------------------------------------------------------------------
# Pure role / due-date / readiness helpers
# ---------------------------------------------------------------------------


def evaluate_required_roles(
    contract: Contract,
    cycle: ReviewCycle | None = None,
) -> list[ApproverRole]:
    """Return required reviewer roles for this contract/cycle (D3, O4, S3)."""
    settings = get_review_settings()
    required: list[ApproverRole] = [ApproverRole.LEGAL]

    effective_value = (
        cycle.proposed_value
        if cycle is not None and cycle.proposed_value is not None
        else contract.value
    )
    if effective_value is not None and effective_value > Decimal(settings.finance_review_threshold):
        required.append(ApproverRole.FINANCE)

    if contract.category in SECURITY_TRIGGER_CATEGORIES:
        required.append(ApproverRole.SECURITY)

    return required


def compute_suggested_due_date(contract: Contract, today: date) -> date:
    """Return notice_deadline - REVIEW_DUE_BUFFER_DAYS, clamped to at least today + 1 day (O6)."""
    settings = get_review_settings()
    candidate = contract.notice_deadline - timedelta(days=settings.review_due_buffer_days)
    tomorrow = today + timedelta(days=1)
    return max(tomorrow, candidate)


def _step_blocking_reasons(
    contract: Contract, step: ReviewStep, today: date, *, notice_is_future: bool
) -> list[str]:
    reasons: list[str] = []
    if step.reviewer_user_id == contract.owner_user_id:
        reasons.append(f"{step.role.value} reviewer cannot be the contract owner.")
    if step.reviewer is not None and step.reviewer.role in (
        UserRole.ADMIN,
        UserRole.BUSINESS_OWNER,
    ):
        reasons.append(
            f"{step.role.value} step cannot be assigned to an {step.reviewer.role.value} user."
        )
    if step.due_date is None:
        reasons.append(f"{step.role.value} step is missing a due date.")
        return reasons
    if step.due_date <= today:
        reasons.append(
            f"{step.role.value} step due date ({step.due_date.isoformat()}) must be in the future."
        )
    if notice_is_future and step.due_date > contract.notice_deadline:
        reasons.append(
            f"{step.role.value} step due date ({step.due_date.isoformat()}) exceeds "
            f"notice deadline ({contract.notice_deadline.isoformat()})."
        )
    return reasons


def _compute_blocking_reasons(
    contract: Contract,
    cycle: ReviewCycle | None,
    required_roles: list[ApproverRole],
    today: date,
) -> list[str]:
    """Evaluate all Submit-for-review entry gate preconditions (spec section 4.3)."""
    if cycle is None:
        return ["Open a review cycle before submitting."]

    reasons: list[str] = []
    if cycle.status != ReviewCycleStatus.OPEN:
        reasons.append(f"Cycle must be OPEN to submit (current: {cycle.status.value}).")
    if cycle.contract_version_id is None:
        reasons.append("No document version uploaded.")

    steps = sorted(cycle.steps, key=lambda s: s.sequence)
    assigned_roles = {s.role for s in steps}
    for req_role in required_roles:
        if req_role not in assigned_roles:
            reasons.append(f"{req_role.value} reviewer not assigned.")

    if not steps:
        reasons.append("At least one reviewer step must be assigned.")

    notice_is_future = contract.notice_deadline > today
    for step in steps:
        reasons.extend(
            _step_blocking_reasons(contract, step, today, notice_is_future=notice_is_future)
        )
    return reasons


async def get_readiness(
    db: AsyncSession,
    contract: Contract,
) -> ReadinessOut:
    """Build single-source-of-truth ReadinessOut for a contract's review panel."""
    today = business_today()
    cycles = await repository.list_cycles_for_contract(db, contract.id)
    active = next(
        (c for c in cycles if c.status not in _TERMINAL_CYCLE_STATUSES),
        None,
    )
    current = active or (cycles[0] if cycles else None)
    required = evaluate_required_roles(contract, current)
    suggested_due = compute_suggested_due_date(contract, today)

    blocking = _compute_blocking_reasons(contract, current, required, today)
    can_submit = current is not None and current.status == ReviewCycleStatus.OPEN and not blocking

    return ReadinessOut(
        can_submit=can_submit,
        blocking_reasons=blocking,
        required_roles=required,
        suggested_due_date=suggested_due,
        cycle=ReviewCycleOut.model_validate(current) if current else None,
        history=[ReviewCycleOut.model_validate(c) for c in cycles],
    )


# ---------------------------------------------------------------------------
# Authorization helpers
# ---------------------------------------------------------------------------


async def _require_owner_or_procurement_or_admin(
    db: AsyncSession,
    contract: Contract,
    actor: User,
    *,
    method: str,
    path: str,
    action_label: str,
    entity_type: str = "REVIEW_CYCLE",
    entity_id: uuid.UUID | None = None,
) -> None:
    allowed = (
        actor.role in (UserRole.PROCUREMENT, UserRole.ADMIN)
        or contract.owner_user_id == actor.id
    )
    if not allowed:
        await record_permission_denied(
            db,
            actor=actor,
            method=method,
            path=path,
            status_code=403,
            error_code="FORBIDDEN",
            reason=f"Only contract owner, Procurement, or Admin can {action_label}",
            entity_type=entity_type,
            entity_id=entity_id or contract.id,
            contract_id=contract.id,
        )
        raise AppError(
            403,
            "FORBIDDEN",
            f"Only the contract owner, Procurement, or Admin can {action_label}.",
        )


async def _assert_not_admin_actor(
    db: AsyncSession,
    actor: User,
    *,
    method: str,
    path: str,
    entity_type: str,
    entity_id: uuid.UUID,
    contract_id: uuid.UUID,
    reason: str,
) -> None:
    if actor.role == UserRole.ADMIN:
        await record_permission_denied(
            db,
            actor=actor,
            method=method,
            path=path,
            status_code=403,
            error_code="ADMIN_CANNOT_APPROVE",
            reason=reason,
            entity_type=entity_type,
            entity_id=entity_id,
            contract_id=contract_id,
        )
        raise AppError(403, "ADMIN_CANNOT_APPROVE", reason)


# ---------------------------------------------------------------------------
# Cycle lifecycle: create, assign steps, submit
# ---------------------------------------------------------------------------


def _validate_proposed_terms(
    contract: Contract,
    *,
    proposed_start: date | None,
    proposed_expiry: date | None,
    proposed_notice: int | None,
) -> None:
    eff_start = proposed_start or contract.start_date
    eff_expiry = proposed_expiry or contract.expiry_date
    eff_notice = (
        proposed_notice if proposed_notice is not None else contract.notice_period_days
    )
    if eff_expiry <= eff_start:
        raise AppError(
            422,
            "INVALID_DATE_RANGE",
            "Proposed expiry date must be after start date.",
            details=[{"field": "proposed_expiry_date", "issue": "must be after start date"}],
        )
    if eff_expiry - timedelta(days=eff_notice) < eff_start:
        raise AppError(
            422,
            "NOTICE_BEFORE_START",
            "Proposed notice deadline cannot be before start date.",
            details=[
                {"field": "proposed_notice_period_days", "issue": "notice deadline before start"}
            ],
        )


async def _resolve_initial_version_id(
    db: AsyncSession, contract_id: uuid.UUID, requested_id: uuid.UUID | None
) -> uuid.UUID | None:
    if requested_id is not None:
        ver = await db.get(ContractVersion, requested_id)
        if ver is None or ver.contract_id != contract_id:
            raise AppError(
                422,
                "VERSION_NOT_FOUND",
                "Specified contract_version_id does not belong to this contract.",
                details=[{"field": "contract_version_id", "issue": "invalid version"}],
            )
        return requested_id
    latest = await repository.get_latest_version(db, contract_id)
    return latest.id if latest is not None else None


async def create_cycle(
    db: AsyncSession,
    *,
    contract: Contract,
    payload: ReviewCycleCreate,
    actor: User,
    request_path: str,
    request_method: str,
    commit: bool = True,
) -> ReviewCycle:
    """Create a new OPEN ReviewCycle on a contract (spec section 4.3, T2)."""
    await _require_owner_or_procurement_or_admin(
        db,
        contract,
        actor,
        method=request_method,
        path=request_path,
        action_label="open a review cycle",
        entity_type="CONTRACT",
    )

    existing = await repository.get_active_cycle_for_contract(db, contract.id)
    if existing is not None:
        raise AppError(
            409,
            "REVIEW_CYCLE_ALREADY_OPEN",
            "An active review cycle already exists for this contract.",
            details=[
                {
                    "field": "contract_id",
                    "issue": f"active cycle {existing.id} ({existing.status.value})",
                }
            ],
        )

    if payload.purpose == ReviewCyclePurpose.INITIAL_APPROVAL:
        if contract.status != ContractStatus.DRAFT:
            raise AppError(
                422,
                "INVALID_CYCLE_PURPOSE",
                f"INITIAL_APPROVAL requires contract status DRAFT (current: {contract.status.value}).",
            )
    else:
        if contract.status not in _ACTIVE_CYCLE_ELIGIBLE_AMEND_RENEW:
            raise AppError(
                422,
                "INVALID_CYCLE_PURPOSE",
                f"{payload.purpose.value} requires an APPROVED, SIGNED, or ACTIVE contract "
                f"(current: {contract.status.value}).",
            )
        if payload.purpose == ReviewCyclePurpose.RENEWAL and contract.expiry_date < business_today():
            raise AppError(
                422,
                "CONTRACT_EXPIRED",
                "Cannot open a RENEWAL review cycle for an expired contract.",
            )
        supplier = await db.get(Supplier, contract.supplier_id)
        if supplier is not None and supplier.status == SupplierStatus.BLOCKED:
            raise AppError(
                422,
                "SUPPLIER_BLOCKED",
                f"Cannot open a {payload.purpose.value} review cycle for a blocked supplier.",
            )

    _validate_proposed_terms(
        contract,
        proposed_start=payload.proposed_start_date,
        proposed_expiry=payload.proposed_expiry_date,
        proposed_notice=payload.proposed_notice_period_days,
    )

    bound_version_id = await _resolve_initial_version_id(
        db, contract.id, payload.contract_version_id
    )
    baseline = await repository.get_latest_approved_version(db, contract.id)
    round_no = await repository.next_round_no(db, contract.id)

    cycle = ReviewCycle(
        contract_id=contract.id,
        round_no=round_no,
        current_round=1,
        purpose=payload.purpose,
        status=ReviewCycleStatus.OPEN,
        contract_version_id=bound_version_id,
        baseline_version_id=baseline.id if baseline is not None else None,
        created_by=actor.id,
        proposed_value=payload.proposed_value,
        proposed_currency=payload.proposed_currency,
        proposed_start_date=payload.proposed_start_date,
        proposed_expiry_date=payload.proposed_expiry_date,
        proposed_notice_period_days=payload.proposed_notice_period_days,
        proposed_uplift=payload.proposed_uplift,
        proposed_auto_renewal=payload.proposed_auto_renewal,
        change_summary=payload.change_summary.strip() if payload.change_summary else None,
    )
    db.add(cycle)
    await db.flush()

    record_audit_event(
        db,
        entity_type="REVIEW_CYCLE",
        entity_id=cycle.id,
        contract_id=contract.id,
        action=AuditAction.REVIEW_CYCLE_CREATED,
        actor_user_id=actor.id,
        details={
            "purpose": cycle.purpose.value,
            "round_no": cycle.round_no,
            "contract_version_id": str(bound_version_id) if bound_version_id else None,
        },
    )
    if audit_client_var.get() == "mcp":
        record_audit_event(
            db,
            entity_type="REVIEW_CYCLE",
            entity_id=cycle.id,
            contract_id=contract.id,
            action=AuditAction.MCP_ACTION_CONFIRMED,
            actor_user_id=actor.id,
            details={
                "tool": "start_renewal",
                "purpose": cycle.purpose.value,
                "round_no": cycle.round_no,
            },
        )

    if commit:
        await db.commit()
    else:
        await db.flush()
    return await _reload_cycle(db, cycle.id)


def _validate_step_due_date(
    due_date: date | None, contract: Contract, today: date
) -> None:
    if due_date is None:
        return
    if due_date <= today:
        raise AppError(
            422,
            "INVALID_DUE_DATE",
            "Step due date must be strictly in the future.",
            details=[{"field": "due_date", "issue": "must be in the future"}],
        )
    if contract.notice_deadline > today and due_date > contract.notice_deadline:
        raise AppError(
            422,
            "DUE_DATE_AFTER_NOTICE_DEADLINE",
            "Step due date cannot exceed the contract notice deadline.",
            details=[{"field": "due_date", "issue": "exceeds notice_deadline"}],
        )


async def _validate_step_item(
    db: AsyncSession,
    contract: Contract,
    item: ReviewStepIn,
    idx: int,
    today: date,
    seen_roles: set[ApproverRole],
    seen_users: set[uuid.UUID],
    seen_seqs: set[int],
) -> tuple[User, ApproverRole, int, date | None]:
    if item.role in seen_roles:
        raise AppError(
            422,
            "DUPLICATE_STEP_ROLE",
            f"Duplicate role {item.role.value} in review steps.",
            details=[{"field": "steps", "issue": f"duplicate role {item.role.value}"}],
        )
    seen_roles.add(item.role)

    if item.reviewer_user_id in seen_users:
        raise AppError(
            422,
            "DUPLICATE_REVIEWER",
            "The same user cannot be assigned to multiple steps in one cycle.",
            details=[{"field": "steps", "issue": "duplicate reviewer_user_id"}],
        )
    seen_users.add(item.reviewer_user_id)

    if item.reviewer_user_id == contract.owner_user_id:
        raise AppError(
            422,
            "SELF_APPROVAL_NOT_ALLOWED",
            "The contract owner cannot be assigned as a reviewer on their own contract.",
            details=[{"field": "reviewer_user_id", "issue": "owner cannot approve own contract"}],
        )

    user = await db.get(User, item.reviewer_user_id)
    if user is None or not user.active:
        raise AppError(
            422,
            "USER_NOT_FOUND",
            "Assigned reviewer user does not exist or is inactive.",
            details=[{"field": "reviewer_user_id", "issue": "unknown or inactive user"}],
        )
    if user.role in (UserRole.ADMIN, UserRole.BUSINESS_OWNER):
        raise AppError(
            422,
            "INVALID_REVIEWER_ROLE",
            f"Users with role {user.role.value} cannot be assigned as reviewers.",
            details=[{"field": "reviewer_user_id", "issue": f"{user.role.value} cannot review"}],
        )
    if user.role.value != item.role.value:
        raise AppError(
            422,
            "ROLE_MISMATCH",
            f"User {user.full_name} has role {user.role.value}, cannot serve as {item.role.value}.",
            details=[{"field": "role", "issue": "user role mismatch"}],
        )

    seq = item.sequence if item.sequence is not None else idx
    if seq in seen_seqs:
        raise AppError(
            422,
            "DUPLICATE_SEQUENCE",
            f"Duplicate sequence {seq} in review steps.",
            details=[{"field": "sequence", "issue": f"duplicate sequence {seq}"}],
        )
    seen_seqs.add(seq)
    _validate_step_due_date(item.due_date, contract, today)
    return user, item.role, seq, item.due_date


async def assign_steps(
    db: AsyncSession,
    *,
    cycle: ReviewCycle,
    contract: Contract,
    steps_in: list[ReviewStepIn],
    actor: User,
    expected_version: int | None,
    request_path: str,
    request_method: str,
    commit: bool = True,
) -> ReviewCycle:
    """Replace sequential steps on an OPEN ReviewCycle (T1)."""
    await _require_owner_or_procurement_or_admin(
        db,
        contract,
        actor,
        method=request_method,
        path=request_path,
        action_label="assign review steps",
        entity_id=cycle.id,
    )

    locked_cycle = await _lock_cycle(db, cycle.id)
    check_expected_version(
        locked_cycle.version,
        expected_version,
        entity_label="ReviewCycle",
        error_code="STALE_REVIEW_CYCLE_VERSION",
    )

    if locked_cycle.status != ReviewCycleStatus.OPEN:
        raise AppError(
            409,
            "INVALID_STATUS",
            f"Steps can only be modified when cycle is OPEN (current: {locked_cycle.status.value}).",
        )

    today = business_today()
    seen_roles: set[ApproverRole] = set()
    seen_users: set[uuid.UUID] = set()
    seen_seqs: set[int] = set()
    normalized: list[tuple[User, ApproverRole, int, date | None]] = []

    for idx, item in enumerate(steps_in, start=1):
        normalized.append(
            await _validate_step_item(
                db, contract, item, idx, today, seen_roles, seen_users, seen_seqs
            )
        )

    normalized.sort(key=lambda t: t[2])
    for old_step in list(locked_cycle.steps):
        await db.delete(old_step)
    await db.flush()

    for pos, (user, role, _raw_seq, due) in enumerate(normalized, start=1):
        db.add(
            ReviewStep(
                cycle_id=locked_cycle.id,
                role=role,
                sequence=pos,
                status=ReviewStepStatus.PENDING,
                reviewer_user_id=user.id,
                due_date=due,
            )
        )

    locked_cycle.version += 1
    record_audit_event(
        db,
        entity_type="REVIEW_CYCLE",
        entity_id=locked_cycle.id,
        contract_id=contract.id,
        action=AuditAction.APPROVERS_ASSIGNED,
        actor_user_id=actor.id,
        details={
            "cycle_id": str(locked_cycle.id),
            "count": len(normalized),
            "roles": [r.value for _, r, _, _ in normalized],
        },
    )

    if commit:
        await db.commit()
    else:
        await db.flush()
    return await _reload_cycle(db, locked_cycle.id)


async def _notify_active_step_reviewer(
    db: AsyncSession,
    contract: Contract,
    cycle: ReviewCycle,
    step: ReviewStep,
) -> None:
    reviewer = await db.get(User, step.reviewer_user_id)
    if reviewer is None or not reviewer.active:
        return
    due_txt = f" Due {step.due_date.isoformat()}." if step.due_date else ""
    purpose_label = cycle.purpose.value.replace("_", " ").title()
    await notification_service.notify(
        db,
        reviewer,
        contract=contract,
        event_type="REVIEW_CYCLE_SUBMITTED",
        title=f"Review requested ({purpose_label}): {contract.contract_ref}",
        body=(
            f"You are next to review {contract.contract_ref} - {contract.title} "
            f"as {step.role.value.title()} (round {cycle.current_round}).{due_txt}"
        ),
        dedupe_key=f"REVIEW_STEP_ACTIVE:{step.id}:r{cycle.current_round}",
    )


async def submit_cycle(
    db: AsyncSession,
    *,
    cycle: ReviewCycle,
    contract: Contract,
    actor: User,
    expected_version: int | None,
    request_path: str,
    request_method: str,
    commit: bool = True,
) -> ReviewCycle:
    """Validate entry gate and submit OPEN cycle into sequential IN_REVIEW (T2)."""
    await _require_owner_or_procurement_or_admin(
        db,
        contract,
        actor,
        method=request_method,
        path=request_path,
        action_label="submit a review cycle",
        entity_id=cycle.id,
    )

    locked_cycle = await _lock_cycle(db, cycle.id)
    check_expected_version(
        locked_cycle.version,
        expected_version,
        entity_label="ReviewCycle",
        error_code="STALE_REVIEW_CYCLE_VERSION",
    )

    if locked_cycle.status != ReviewCycleStatus.OPEN:
        raise AppError(
            409,
            "INVALID_STATUS",
            f"Only OPEN cycles can be submitted (current: {locked_cycle.status.value}).",
        )

    if locked_cycle.contract_version_id is None:
        latest = await repository.get_latest_version(db, contract.id)
        if latest is not None:
            locked_cycle.contract_version_id = latest.id
            await db.flush()
            locked_cycle = await _lock_cycle(db, cycle.id)

    today = business_today()
    required = evaluate_required_roles(contract, locked_cycle)
    blocking = _compute_blocking_reasons(contract, locked_cycle, required, today)
    if blocking:
        raise AppError(
            422,
            "SUBMIT_PRECONDITIONS_NOT_MET",
            "Cannot submit for review: " + "; ".join(blocking),
            details=[{"field": "readiness", "issue": reason} for reason in blocking],
        )

    now = datetime.now(UTC)
    steps = sorted(locked_cycle.steps, key=lambda s: s.sequence)
    first_step = steps[0]
    first_step.status = ReviewStepStatus.IN_REVIEW

    locked_cycle.status = ReviewCycleStatus.IN_REVIEW
    locked_cycle.submitted_by = actor.id
    locked_cycle.submitted_at = now
    locked_cycle.version += 1

    if (
        locked_cycle.purpose == ReviewCyclePurpose.INITIAL_APPROVAL
        and contract.status == ContractStatus.DRAFT
    ):
        contract.status = ContractStatus.IN_REVIEW
        contract.version += 1
    contract.next_action_text = f"{first_step.role.value.title()} review in progress"
    contract.next_action_owner_id = first_step.reviewer_user_id
    contract.next_action_due = first_step.due_date

    ver_no = (
        locked_cycle.contract_version.version_no
        if locked_cycle.contract_version is not None
        else None
    )
    db.add(
        ReviewRoundEvent(
            cycle_id=locked_cycle.id,
            round_no=locked_cycle.current_round,
            event_type="SUBMITTED",
            actor_user_id=actor.id,
            version_no=ver_no,
            payload={
                "purpose": locked_cycle.purpose.value,
                "first_step_role": first_step.role.value,
            },
        )
    )

    record_audit_event(
        db,
        entity_type="REVIEW_CYCLE",
        entity_id=locked_cycle.id,
        contract_id=contract.id,
        action=AuditAction.REVIEW_CYCLE_SUBMITTED,
        actor_user_id=actor.id,
        details={
            "purpose": locked_cycle.purpose.value,
            "round_no": locked_cycle.round_no,
            "current_round": locked_cycle.current_round,
            "first_step_role": first_step.role.value,
        },
    )

    await _notify_active_step_reviewer(db, contract, locked_cycle, first_step)

    if commit:
        await db.commit()
    else:
        await db.flush()
    return await _reload_cycle(db, locked_cycle.id)


# ---------------------------------------------------------------------------
# Reviewer screen payload (review-view)
# ---------------------------------------------------------------------------


def _fmt_money(val: Decimal | float | None, cur: str | None) -> str | None:
    if val is None:
        return None
    return f"{cur or ''} {val:,.2f}".strip()


def _build_what_changed(contract: Contract, cycle: ReviewCycle) -> list[DiffLineOut]:
    """Build deterministic structured diff vs contract / baseline version (O5, never AI)."""
    diffs: list[DiffLineOut] = []

    if (
        cycle.baseline_version is not None
        and cycle.contract_version is not None
        and cycle.baseline_version_id != cycle.contract_version_id
    ):
        diffs.append(
            DiffLineOut(
                field="document_version",
                label="Document version",
                previous=f"v{cycle.baseline_version.version_no} ({cycle.baseline_version.file_name})",
                current=f"v{cycle.contract_version.version_no} ({cycle.contract_version.file_name})",
            )
        )

    if cycle.proposed_value is not None or cycle.proposed_currency is not None:
        new_val = cycle.proposed_value if cycle.proposed_value is not None else contract.value
        new_cur = cycle.proposed_currency or contract.currency
        if new_val != contract.value or new_cur != contract.currency:
            diffs.append(
                DiffLineOut(
                    field="value",
                    label="Contract value",
                    previous=_fmt_money(contract.value, contract.currency),
                    current=_fmt_money(new_val, new_cur),
                )
            )

    scalar_specs: list[tuple[str, str, object, object, str | None]] = [
        ("uplift", "Price uplift", contract.uplift or "None", cycle.proposed_uplift, None),
        (
            "start_date",
            "Start date",
            contract.start_date.isoformat(),
            cycle.proposed_start_date.isoformat() if cycle.proposed_start_date else None,
            contract.start_date.isoformat(),
        ),
        (
            "expiry_date",
            "Expiry date",
            contract.expiry_date.isoformat(),
            cycle.proposed_expiry_date.isoformat() if cycle.proposed_expiry_date else None,
            contract.expiry_date.isoformat(),
        ),
        (
            "notice_period_days",
            "Notice period",
            f"{contract.notice_period_days} days",
            (
                f"{cycle.proposed_notice_period_days} days"
                if cycle.proposed_notice_period_days is not None
                else None
            ),
            f"{contract.notice_period_days} days",
        ),
        (
            "auto_renewal",
            "Auto-renewal",
            "Yes" if contract.auto_renewal else "No",
            (
                ("Yes" if cycle.proposed_auto_renewal else "No")
                if cycle.proposed_auto_renewal is not None
                else None
            ),
            "Yes" if contract.auto_renewal else "No",
        ),
    ]
    for field, label, prev_val, new_val, cmp_prev in scalar_specs:
        if new_val is not None and new_val != (cmp_prev if cmp_prev is not None else contract.uplift):
            diffs.append(
                DiffLineOut(
                    field=field,
                    label=label,
                    previous=str(prev_val),
                    current=str(new_val),
                )
            )

    if cycle.change_summary:
        diffs.append(
            DiffLineOut(
                field="change_summary",
                label="Summary of changes",
                previous=None,
                current=cycle.change_summary,
            )
        )
    return diffs


def _build_key_terms(contract: Contract, cycle: ReviewCycle) -> KeyTermsCardOut:
    eff_value = cycle.proposed_value if cycle.proposed_value is not None else contract.value
    eff_currency = cycle.proposed_currency or contract.currency
    eff_uplift = cycle.proposed_uplift if cycle.proposed_uplift is not None else contract.uplift
    eff_start = cycle.proposed_start_date or contract.start_date
    eff_expiry = cycle.proposed_expiry_date or contract.expiry_date
    eff_notice = (
        cycle.proposed_notice_period_days
        if cycle.proposed_notice_period_days is not None
        else contract.notice_period_days
    )
    eff_auto_renewal = (
        cycle.proposed_auto_renewal
        if cycle.proposed_auto_renewal is not None
        else contract.auto_renewal
    )
    return KeyTermsCardOut(
        value=float(eff_value) if eff_value is not None else None,
        currency=eff_currency,
        uplift=eff_uplift,
        start_date=eff_start,
        expiry_date=eff_expiry,
        notice_period_days=eff_notice,
        notice_deadline=eff_expiry - timedelta(days=eff_notice),
        auto_renewal=eff_auto_renewal,
    )


async def get_review_view(
    db: AsyncSession,
    *,
    cycle: ReviewCycle,
    contract: Contract,
    viewer: User,
) -> ReviewViewOut:
    """Assemble full reviewer screen payload for GET /review-cycles/{id}/review-view."""
    steps = sorted(cycle.steps, key=lambda s: s.sequence)
    active_step = next((s for s in steps if s.status == ReviewStepStatus.IN_REVIEW), None)
    my_step = next((s for s in steps if s.reviewer_user_id == viewer.id), None)
    checklist_step = my_step or active_step

    checklist_items: list[ChecklistItemOut] = []
    if checklist_step is not None:
        raw_items = ROLE_CHECKLISTS.get(checklist_step.role, [])
        checked_map = checklist_step.checklist or {}
        checklist_items = [
            ChecklistItemOut(
                key=item["key"],
                label=item["label"],
                checked=bool(checked_map.get(item["key"], False)),
            )
            for item in raw_items
        ]

    recorded_decision = None
    recorded_at = None
    recorded_reason = None
    if checklist_step is not None:
        current_round_decisions = [
            ev
            for ev in cycle.round_events
            if ev.round_no == cycle.current_round
            and ev.event_type == "DECISION"
            and ev.step_id == checklist_step.id
        ]
        if current_round_decisions:
            latest_ev = current_round_decisions[-1]
            if latest_ev.decision:
                recorded_decision = ReviewStepDecision(latest_ev.decision)
            recorded_at = latest_ev.created_at
            recorded_reason = latest_ev.reason

    ver = cycle.contract_version
    return ReviewViewOut(
        cycle_id=cycle.id,
        contract_id=contract.id,
        contract_ref=contract.contract_ref,
        contract_title=contract.title,
        category=contract.category,
        purpose=cycle.purpose,
        status=cycle.status,
        current_round=cycle.current_round,
        document_version_id=ver.id if ver else None,
        document_version_no=ver.version_no if ver else None,
        document_file_name=ver.file_name if ver else None,
        document_mime_type=ver.mime_type if ver else None,
        document_note=ver.note if ver else None,
        baseline_version_no=(
            cycle.baseline_version.version_no if cycle.baseline_version else None
        ),
        new_document_uploaded=(
            cycle.baseline_version_id is not None
            and cycle.contract_version_id is not None
            and cycle.baseline_version_id != cycle.contract_version_id
        ),
        what_changed=_build_what_changed(contract, cycle),
        key_terms=_build_key_terms(contract, cycle),
        active_step=ReviewStepOut.model_validate(active_step) if active_step else None,
        my_step=ReviewStepOut.model_validate(my_step) if my_step else None,
        checklist=checklist_items,
        recorded_decision_current_round=recorded_decision,
        recorded_at_current_round=recorded_at,
        recorded_reason_current_round=recorded_reason,
        round_events=[ReviewRoundEventOut.model_validate(ev) for ev in cycle.round_events],
    )


# ---------------------------------------------------------------------------
# Completion paths (T5) & Reviewer Decisions (T3) & Delegation (T3)
# ---------------------------------------------------------------------------


def _apply_proposed_terms_to_contract(contract: Contract, cycle: ReviewCycle) -> list[str]:
    """Apply cycle proposed terms onto contract (for AMENDMENT completion)."""
    field_map = (
        ("proposed_value", "value"),
        ("proposed_currency", "currency"),
        ("proposed_start_date", "start_date"),
        ("proposed_expiry_date", "expiry_date"),
        ("proposed_notice_period_days", "notice_period_days"),
        ("proposed_uplift", "uplift"),
        ("proposed_auto_renewal", "auto_renewal"),
    )
    applied: list[str] = []
    for src, dst in field_map:
        val = getattr(cycle, src)
        if val is not None and val != getattr(contract, dst):
            setattr(contract, dst, val)
            applied.append(dst)
    return applied


async def _complete_cycle_on_all_approved(
    db: AsyncSession,
    *,
    cycle: ReviewCycle,
    contract: Contract,
    actor: User,
) -> None:
    """Finalize cycle when every non-skipped step is APPROVED (spec section 4.4, T5)."""
    cycle.status = ReviewCycleStatus.APPROVED
    cycle.closed_at = datetime.now(UTC)

    if cycle.contract_version_id is not None:
        versions = await repository.list_contract_versions(db, contract.id)
        for v in versions:
            if v.id != cycle.contract_version_id and v.version_status == VersionStatus.APPROVED:
                v.version_status = VersionStatus.SUPERSEDED
        await db.flush()
        target_ver = next((v for v in versions if v.id == cycle.contract_version_id), None)
        if target_ver is not None and target_ver.version_status != VersionStatus.APPROVED:
            target_ver.version_status = VersionStatus.APPROVED
            record_audit_event(
                db,
                entity_type="CONTRACT_VERSION",
                entity_id=target_ver.id,
                contract_id=contract.id,
                action=AuditAction.VERSION_APPROVED,
                actor_user_id=actor.id,
                details={"version_no": target_ver.version_no, "cycle_id": str(cycle.id)},
            )

    if cycle.purpose == ReviewCyclePurpose.INITIAL_APPROVAL:
        contract.status = ContractStatus.APPROVED
        contract.next_action_text = "Upload signed copy"
        contract.next_action_owner_id = contract.owner_user_id
        contract.version += 1
    elif cycle.purpose == ReviewCyclePurpose.AMENDMENT:
        applied = _apply_proposed_terms_to_contract(contract, cycle)
        contract.next_action_text = None
        contract.next_action_owner_id = None
        contract.next_action_due = None
        contract.version += 1
        if applied:
            record_audit_event(
                db,
                entity_type="CONTRACT",
                entity_id=contract.id,
                contract_id=contract.id,
                action=AuditAction.CONTRACT_UPDATED,
                actor_user_id=actor.id,
                details={"changed_fields": applied, "via_amendment_cycle": str(cycle.id)},
            )
    elif cycle.purpose == ReviewCyclePurpose.RENEWAL:
        contract.next_action_text = "Record renewal outcome"
        contract.next_action_owner_id = contract.owner_user_id
        contract.next_action_due = contract.notice_deadline
        contract.version += 1


async def _notify_owner_and_procurement(
    db: AsyncSession,
    contract: Contract,
    *,
    title: str,
    body: str,
    dedupe_prefix: str,
) -> None:
    proc_users = await repository.get_active_procurement_users(db)
    owner = await db.get(User, contract.owner_user_id)
    recipients = {u.id: u for u in proc_users}
    if owner and owner.active:
        recipients[owner.id] = owner
    for recipient in recipients.values():
        await notification_service.notify(
            db,
            recipient,
            contract=contract,
            event_type="REVIEW_STEP_DECIDED",
            title=title,
            body=body,
            dedupe_key=f"{dedupe_prefix}:{recipient.id}",
        )


async def _handle_approve_decision(
    db: AsyncSession,
    *,
    cycle: ReviewCycle,
    step: ReviewStep,
    contract: Contract,
    payload: ReviewStepDecisionRequest,
    actor: User,
    ver_no: int | None,
) -> None:
    step.status = ReviewStepStatus.APPROVED
    step.decision_category = payload.decision_category
    step.decision_reason = payload.decision_reason.strip() if payload.decision_reason else None

    db.add(
        ReviewRoundEvent(
            cycle_id=cycle.id,
            round_no=cycle.current_round,
            event_type="DECISION",
            actor_user_id=actor.id,
            step_id=step.id,
            role=step.role,
            decision=ReviewStepDecision.APPROVE.value,
            reason=step.decision_reason,
            version_no=ver_no,
        )
    )

    steps = sorted(cycle.steps, key=lambda s: s.sequence)
    next_step = next(
        (s for s in steps if s.id != step.id and s.status == ReviewStepStatus.PENDING),
        None,
    )
    if next_step is not None:
        next_step.status = ReviewStepStatus.IN_REVIEW
        contract.next_action_text = f"{next_step.role.value.title()} review in progress"
        contract.next_action_owner_id = next_step.reviewer_user_id
        contract.next_action_due = next_step.due_date
        await _notify_active_step_reviewer(db, contract, cycle, next_step)
    else:
        await _complete_cycle_on_all_approved(
            db, cycle=cycle, contract=contract, actor=actor
        )


async def _handle_return_or_reject_decision(
    db: AsyncSession,
    *,
    cycle: ReviewCycle,
    step: ReviewStep,
    contract: Contract,
    payload: ReviewStepDecisionRequest,
    actor: User,
    ver_no: int | None,
    now: datetime,
) -> None:
    if payload.decision_category is None or not payload.decision_reason or not payload.decision_reason.strip():
        raise AppError(
            422,
            "RETURN_REASON_REQUIRED",
            "decision_category and decision_reason are required when returning or rejecting.",
        )

    cleaned_reason = payload.decision_reason.strip()
    cat_val = payload.decision_category.value
    step.decision_category = payload.decision_category
    step.decision_reason = cleaned_reason

    is_reject = payload.decision == ReviewStepDecision.REJECT
    if is_reject:
        step.status = ReviewStepStatus.REJECTED
        cycle.status = ReviewCycleStatus.REJECTED
        cycle.closed_at = now
        if cycle.purpose == ReviewCyclePurpose.INITIAL_APPROVAL:
            contract.status = ContractStatus.DRAFT
            contract.version += 1
        contract.next_action_text = None
        contract.next_action_owner_id = None
        contract.next_action_due = None
        verb = "Rejected"
        dedupe = f"REVIEW_REJECTED:{step.id}:r{cycle.current_round}"
    else:
        step.status = ReviewStepStatus.RETURNED
        cycle.status = ReviewCycleStatus.RETURNED
        contract.next_action_text = "Respond to review return"
        contract.next_action_owner_id = contract.owner_user_id
        verb = "Returned"
        dedupe = f"REVIEW_RETURNED:{step.id}:r{cycle.current_round}"

    db.add(
        ReviewRoundEvent(
            cycle_id=cycle.id,
            round_no=cycle.current_round,
            event_type="DECISION",
            actor_user_id=actor.id,
            step_id=step.id,
            role=step.role,
            decision=payload.decision.value,
            decision_category=cat_val,
            reason=cleaned_reason,
            version_no=ver_no,
        )
    )
    await _notify_owner_and_procurement(
        db,
        contract,
        title=f"{verb}: {contract.contract_ref}",
        body=(
            f"{actor.full_name} ({step.role.value.title()}) {verb.lower()} "
            f'{contract.contract_ref} ({cat_val}): "{cleaned_reason}"'
        ),
        dedupe_prefix=dedupe,
    )


async def record_step_decision(
    db: AsyncSession,
    *,
    cycle: ReviewCycle,
    step_id: uuid.UUID,
    contract: Contract,
    payload: ReviewStepDecisionRequest,
    actor: User,
    expected_version: int | None,
    request_path: str,
    request_method: str,
    commit: bool = True,
) -> ReviewCycle:
    """Record APPROVE, RETURN, or REJECT on the active IN_REVIEW step (D1, D2, D5, T3)."""
    await _assert_not_admin_actor(
        db,
        actor,
        method=request_method,
        path=request_path,
        entity_type="REVIEW_CYCLE",
        entity_id=cycle.id,
        contract_id=contract.id,
        reason="Admin cannot approve, return, or reject on behalf of a reviewer",
    )

    locked_cycle = await _lock_cycle(db, cycle.id)
    check_expected_version(
        locked_cycle.version,
        expected_version,
        entity_label="ReviewCycle",
        error_code="STALE_REVIEW_CYCLE_VERSION",
    )

    if locked_cycle.status != ReviewCycleStatus.IN_REVIEW:
        raise AppError(
            409,
            "INVALID_STATUS",
            f"Decisions can only be recorded when cycle is IN_REVIEW (current: {locked_cycle.status.value}).",
        )

    if (
        payload.expected_version_id is not None
        and locked_cycle.contract_version_id != payload.expected_version_id
    ):
        raise AppError(
            409,
            "DOCUMENT_CHANGED",
            "A newer document version is now attached to this review cycle. Refresh before deciding.",
        )

    step = await repository.get_step_by_id(db, locked_cycle.id, step_id, for_update=True)
    if step is None:
        raise AppError(404, "REVIEW_STEP_NOT_FOUND", "Review step not found.")

    if step.reviewer_user_id != actor.id:
        await record_permission_denied(
            db,
            actor=actor,
            method=request_method,
            path=request_path,
            status_code=403,
            error_code="FORBIDDEN",
            reason="Only the assigned reviewer of this step can record a decision",
            entity_type="REVIEW_STEP",
            entity_id=step.id,
            contract_id=contract.id,
        )
        raise AppError(403, "FORBIDDEN", "You are not the assigned reviewer for this step.")

    if step.status != ReviewStepStatus.IN_REVIEW:
        raise AppError(
            409,
            "STEP_NOT_ACTIVE",
            f"Only the currently active IN_REVIEW step can be decided (step status: {step.status.value}).",
        )

    now = datetime.now(UTC)
    if payload.checklist is not None:
        step.checklist = payload.checklist
    step.decision = payload.decision
    step.decided_at = now
    ver_no = (
        locked_cycle.contract_version.version_no
        if locked_cycle.contract_version is not None
        else None
    )

    if payload.decision == ReviewStepDecision.APPROVE:
        await _handle_approve_decision(
            db,
            cycle=locked_cycle,
            step=step,
            contract=contract,
            payload=payload,
            actor=actor,
            ver_no=ver_no,
        )
    else:
        await _handle_return_or_reject_decision(
            db,
            cycle=locked_cycle,
            step=step,
            contract=contract,
            payload=payload,
            actor=actor,
            ver_no=ver_no,
            now=now,
        )

    locked_cycle.version += 1
    record_audit_event(
        db,
        entity_type="REVIEW_STEP",
        entity_id=step.id,
        contract_id=contract.id,
        action=AuditAction.REVIEW_STEP_DECIDED,
        actor_user_id=actor.id,
        details={
            "cycle_id": str(locked_cycle.id),
            "round": locked_cycle.current_round,
            "role": step.role.value,
            "decision": payload.decision.value,
            "decision_category": (
                payload.decision_category.value if payload.decision_category else None
            ),
        },
    )

    if commit:
        await db.commit()
    else:
        await db.flush()
    return await _reload_cycle(db, locked_cycle.id)


async def _validate_delegatee(
    db: AsyncSession,
    contract: Contract,
    cycle: ReviewCycle,
    step: ReviewStep,
    delegatee_user_id: uuid.UUID,
) -> User:
    delegatee = await db.get(User, delegatee_user_id)
    if delegatee is None or not delegatee.active:
        raise AppError(422, "USER_NOT_FOUND", "Delegatee user not found or inactive.")
    if delegatee.role.value != step.role.value:
        raise AppError(
            422,
            "ROLE_MISMATCH",
            f"Delegatee must have role {step.role.value} (got {delegatee.role.value}).",
        )
    if delegatee.id == contract.owner_user_id:
        raise AppError(
            422,
            "SELF_APPROVAL_NOT_ALLOWED",
            "Cannot delegate to the contract owner.",
        )
    if any(s.id != step.id and s.reviewer_user_id == delegatee.id for s in cycle.steps):
        raise AppError(
            422,
            "DUPLICATE_REVIEWER",
            "Delegatee is already assigned to another step in this cycle.",
        )
    return delegatee


async def delegate_step(
    db: AsyncSession,
    *,
    cycle: ReviewCycle,
    step_id: uuid.UUID,
    contract: Contract,
    payload: ReviewStepDelegateRequest,
    actor: User,
    expected_version: int | None,
    request_path: str,
    request_method: str,
    commit: bool = True,
) -> ReviewCycle:
    """Explicitly delegate a PENDING or IN_REVIEW step to another eligible user of the same role (D5, S8)."""
    locked_cycle = await _lock_cycle(db, cycle.id)
    check_expected_version(
        locked_cycle.version,
        expected_version,
        entity_label="ReviewCycle",
        error_code="STALE_REVIEW_CYCLE_VERSION",
    )

    if locked_cycle.status in _TERMINAL_CYCLE_STATUSES:
        raise AppError(409, "INVALID_STATUS", "Cannot delegate a step on a closed cycle.")

    step = await repository.get_step_by_id(db, locked_cycle.id, step_id, for_update=True)
    if step is None:
        raise AppError(404, "REVIEW_STEP_NOT_FOUND", "Review step not found.")

    if step.status not in (ReviewStepStatus.PENDING, ReviewStepStatus.IN_REVIEW):
        raise AppError(
            409,
            "INVALID_STATUS",
            f"Only PENDING or IN_REVIEW steps can be delegated (current: {step.status.value}).",
        )

    can_delegate = (
        step.reviewer_user_id == actor.id
        or actor.role in (UserRole.PROCUREMENT, UserRole.ADMIN)
    )
    if not can_delegate:
        await record_permission_denied(
            db,
            actor=actor,
            method=request_method,
            path=request_path,
            status_code=403,
            error_code="FORBIDDEN",
            reason="Only the assigned reviewer, Procurement, or Admin can delegate a step",
            entity_type="REVIEW_STEP",
            entity_id=step.id,
            contract_id=contract.id,
        )
        raise AppError(403, "FORBIDDEN", "Not authorised to delegate this step.")

    delegatee = await _validate_delegatee(
        db, contract, locked_cycle, step, payload.delegatee_user_id
    )

    previous_user_id = step.reviewer_user_id
    step.delegated_from_user_id = previous_user_id
    step.reviewer_user_id = delegatee.id
    step.delegated_at = datetime.now(UTC)
    locked_cycle.version += 1

    if step.status == ReviewStepStatus.IN_REVIEW:
        contract.next_action_owner_id = delegatee.id

    cleaned_reason = payload.reason.strip()
    db.add(
        ReviewRoundEvent(
            cycle_id=locked_cycle.id,
            round_no=locked_cycle.current_round,
            event_type="DELEGATED",
            actor_user_id=actor.id,
            step_id=step.id,
            role=step.role,
            reason=cleaned_reason,
            payload={
                "from_user_id": str(previous_user_id),
                "to_user_id": str(delegatee.id),
            },
        )
    )

    record_audit_event(
        db,
        entity_type="REVIEW_STEP",
        entity_id=step.id,
        contract_id=contract.id,
        action=AuditAction.REVIEW_STEP_DELEGATED,
        actor_user_id=actor.id,
        details={
            "cycle_id": str(locked_cycle.id),
            "role": step.role.value,
            "from_user_id": str(previous_user_id),
            "to_user_id": str(delegatee.id),
            "reason": cleaned_reason,
        },
    )

    prev_user = await db.get(User, previous_user_id)
    owner = await db.get(User, contract.owner_user_id)
    for recipient in {u for u in (delegatee, prev_user, owner) if u and u.active}:
        await notification_service.notify(
            db,
            recipient,
            contract=contract,
            event_type="REVIEW_STEP_DELEGATED",
            title=f"Review delegated ({step.role.value.title()}): {contract.contract_ref}",
            body=(
                f"{actor.full_name} delegated {step.role.value.title()} review for "
                f'{contract.contract_ref} to {delegatee.full_name}: "{cleaned_reason}"'
            ),
            dedupe_key=f"REVIEW_DELEGATED:{step.id}:v{locked_cycle.version}:{recipient.id}",
        )

    if commit:
        await db.commit()
    else:
        await db.flush()
    return await _reload_cycle(db, locked_cycle.id)


# ---------------------------------------------------------------------------
# Return & Resubmit loop with selective re-review matrix (T4)
# ---------------------------------------------------------------------------


def _apply_selective_reset(
    steps: list[ReviewStep],
    *,
    new_version_uploaded: bool,
    commercial_changed: bool,
    dates_or_notice_changed: bool,
    category: object,
) -> set[ApproverRole]:
    """Return set of roles that must re-review and reset their steps to PENDING (spec section 4.4)."""
    reset_roles: set[ApproverRole] = {
        s.role for s in steps if s.status == ReviewStepStatus.RETURNED
    }

    if new_version_uploaded:
        reset_roles.add(ApproverRole.LEGAL)
        if category in SECURITY_TRIGGER_CATEGORIES:
            reset_roles.add(ApproverRole.SECURITY)

    if commercial_changed:
        reset_roles.add(ApproverRole.FINANCE)

    if dates_or_notice_changed:
        reset_roles.add(ApproverRole.LEGAL)
        reset_roles.add(ApproverRole.FINANCE)

    for s in steps:
        if s.role in reset_roles:
            s.status = ReviewStepStatus.PENDING
            s.decision = None
            s.decision_category = None
            s.decision_reason = None
            s.decided_at = None
            s.checklist = None

    return reset_roles


def _apply_resubmit_proposed_changes(
    cycle: ReviewCycle,
    payload: ReviewCycleResubmitRequest,
) -> tuple[bool, bool]:
    """Update proposed fields on cycle during resubmit; return (commercial_changed, dates_changed)."""
    commercial_changed = False
    dates_changed = False

    for attr in ("proposed_value", "proposed_currency", "proposed_uplift"):
        new_val = getattr(payload, attr)
        if new_val is not None and new_val != getattr(cycle, attr):
            setattr(cycle, attr, new_val)
            commercial_changed = True

    for attr in (
        "proposed_start_date",
        "proposed_expiry_date",
        "proposed_notice_period_days",
        "proposed_auto_renewal",
    ):
        new_val = getattr(payload, attr)
        if new_val is not None and new_val != getattr(cycle, attr):
            setattr(cycle, attr, new_val)
            dates_changed = True

    if payload.change_summary is not None:
        cycle.change_summary = payload.change_summary.strip()

    return commercial_changed, dates_changed


async def _resolve_resubmit_version_id(
    db: AsyncSession,
    contract: Contract,
    locked_cycle: ReviewCycle,
    requested_version_id: uuid.UUID | None,
) -> uuid.UUID | None:
    if requested_version_id is not None:
        ver = await db.get(ContractVersion, requested_version_id)
        if ver is None or ver.contract_id != contract.id:
            raise AppError(422, "VERSION_NOT_FOUND", "Invalid contract_version_id for resubmit.")
        return requested_version_id
    latest_ver = await repository.get_latest_version(db, contract.id)
    return latest_ver.id if latest_ver else locked_cycle.contract_version_id


async def resubmit_cycle(
    db: AsyncSession,
    *,
    cycle: ReviewCycle,
    contract: Contract,
    payload: ReviewCycleResubmitRequest,
    actor: User,
    expected_version: int | None,
    request_path: str,
    request_method: str,
    commit: bool = True,
) -> ReviewCycle:
    """Resubmit a RETURNED cycle after resolving via new version and/or response per return reason (T4)."""
    await _require_owner_or_procurement_or_admin(
        db,
        contract,
        actor,
        method=request_method,
        path=request_path,
        action_label="resubmit a returned review cycle",
        entity_id=cycle.id,
    )

    locked_cycle = await _lock_cycle(db, cycle.id)
    check_expected_version(
        locked_cycle.version,
        expected_version,
        entity_label="ReviewCycle",
        error_code="STALE_REVIEW_CYCLE_VERSION",
    )

    if locked_cycle.status != ReviewCycleStatus.RETURNED:
        raise AppError(
            409,
            "INVALID_STATUS",
            f"Only RETURNED cycles can be resubmitted (current: {locked_cycle.status.value}).",
        )

    target_version_id = await _resolve_resubmit_version_id(
        db, contract, locked_cycle, payload.contract_version_id
    )
    new_version_uploaded = (
        target_version_id is not None
        and target_version_id != locked_cycle.contract_version_id
    )

    steps = sorted(locked_cycle.steps, key=lambda s: s.sequence)
    returned_steps = [s for s in steps if s.status == ReviewStepStatus.RETURNED]
    response_by_step = {
        r.step_id: r.owner_response.strip()
        for r in payload.step_responses
        if r.owner_response.strip()
    }

    if not new_version_uploaded:
        missing = [s.role.value for s in returned_steps if s.id not in response_by_step]
        if missing:
            raise AppError(
                422,
                "RESUBMIT_RESPONSE_OR_VERSION_REQUIRED",
                "Upload a new document version or provide a response for every returned step ("
                + ", ".join(missing)
                + ").",
                details=[
                    {"field": "step_responses", "issue": f"missing response for {', '.join(missing)}"}
                ],
            )

    now = datetime.now(UTC)
    for step in steps:
        if step.id in response_by_step:
            step.owner_response = response_by_step[step.id]
            step.responded_at = now

    commercial_changed, dates_changed = _apply_resubmit_proposed_changes(locked_cycle, payload)
    _validate_proposed_terms(
        contract,
        proposed_start=locked_cycle.proposed_start_date,
        proposed_expiry=locked_cycle.proposed_expiry_date,
        proposed_notice=locked_cycle.proposed_notice_period_days,
    )

    locked_cycle.contract_version_id = target_version_id
    locked_cycle.current_round += 1
    locked_cycle.status = ReviewCycleStatus.IN_REVIEW
    locked_cycle.version += 1

    reset_roles = _apply_selective_reset(
        steps,
        new_version_uploaded=new_version_uploaded,
        commercial_changed=commercial_changed,
        dates_or_notice_changed=dates_changed,
        category=contract.category,
    )
    first_pending = next((s for s in steps if s.status == ReviewStepStatus.PENDING), None)

    bound_ver = await db.get(ContractVersion, target_version_id) if target_version_id else None
    db.add(
        ReviewRoundEvent(
            cycle_id=locked_cycle.id,
            round_no=locked_cycle.current_round,
            event_type="RESUBMITTED",
            actor_user_id=actor.id,
            version_no=bound_ver.version_no if bound_ver else None,
            owner_response="; ".join(response_by_step.values()) if response_by_step else None,
            payload={
                "new_version_uploaded": new_version_uploaded,
                "reset_roles": sorted(r.value for r in reset_roles),
                "step_responses": {str(k): v for k, v in response_by_step.items()},
            },
        )
    )

    record_audit_event(
        db,
        entity_type="REVIEW_CYCLE",
        entity_id=locked_cycle.id,
        contract_id=contract.id,
        action=AuditAction.REVIEW_CYCLE_RESUBMITTED,
        actor_user_id=actor.id,
        details={
            "current_round": locked_cycle.current_round,
            "new_version_uploaded": new_version_uploaded,
            "reset_roles": sorted(r.value for r in reset_roles),
        },
    )

    if first_pending is not None:
        first_pending.status = ReviewStepStatus.IN_REVIEW
        contract.next_action_text = f"{first_pending.role.value.title()} review in progress"
        contract.next_action_owner_id = first_pending.reviewer_user_id
        contract.next_action_due = first_pending.due_date
        await _notify_active_step_reviewer(db, contract, locked_cycle, first_pending)
    else:
        await _complete_cycle_on_all_approved(
            db, cycle=locked_cycle, contract=contract, actor=actor
        )

    if commit:
        await db.commit()
    else:
        await db.flush()
    return await _reload_cycle(db, locked_cycle.id)


# ---------------------------------------------------------------------------
# Renewal Outcome & Notice Proof & Due List (T5)
# ---------------------------------------------------------------------------


def _apply_renewal_outcome_to_contract(
    contract: Contract,
    cycle: ReviewCycle,
    *,
    decision: RenewalDecision,
    eff_expiry: date | None,
    eff_notice: int | None,
    actor: User,
) -> None:
    if decision == RenewalDecision.RENEW:
        if eff_expiry is None or eff_expiry <= contract.expiry_date:
            raise AppError(
                422,
                "VALIDATION_ERROR",
                "RENEW requires new_expiry_date strictly after current expiry_date.",
                details=[{"field": "new_expiry_date", "issue": "must be after current expiry_date"}],
            )
        contract.expiry_date = eff_expiry
        if eff_notice is not None:
            contract.notice_period_days = eff_notice
        if cycle.proposed_value is not None:
            contract.value = cycle.proposed_value
        if cycle.proposed_currency is not None:
            contract.currency = cycle.proposed_currency
        if cycle.proposed_uplift is not None:
            contract.uplift = cycle.proposed_uplift
        if cycle.proposed_auto_renewal is not None:
            contract.auto_renewal = cycle.proposed_auto_renewal
        contract.next_action_text = "Record renewal notice proof"
        contract.next_action_owner_id = contract.owner_user_id
    elif decision == RenewalDecision.TERMINATE:
        contract.status = ContractStatus.TERMINATED
        contract.next_action_text = "Send termination notice"
        contract.next_action_owner_id = actor.id
    else:
        contract.next_action_text = "Renegotiate terms - open amendment or renewal draft"
        contract.next_action_owner_id = contract.owner_user_id


async def record_renewal_decision(
    db: AsyncSession,
    *,
    cycle: ReviewCycle,
    contract: Contract,
    payload: RenewalOutcomeRequest,
    actor: User,
    expected_version: int | None,
    request_path: str,
    request_method: str,
    commit: bool = True,
) -> ReviewCycle:
    """Owner or Procurement records RENEW | RENEGOTIATE | TERMINATE after RENEWAL cycle APPROVED."""
    await _assert_not_admin_actor(
        db,
        actor,
        method=request_method,
        path=request_path,
        entity_type="REVIEW_CYCLE",
        entity_id=cycle.id,
        contract_id=contract.id,
        reason="Admin cannot record renewal decisions",
    )

    if contract.owner_user_id != actor.id and actor.role != UserRole.PROCUREMENT:
        await record_permission_denied(
            db,
            actor=actor,
            method=request_method,
            path=request_path,
            status_code=403,
            error_code="FORBIDDEN",
            reason="Only contract owner or Procurement can record a renewal decision",
            entity_type="REVIEW_CYCLE",
            entity_id=cycle.id,
            contract_id=contract.id,
        )
        raise AppError(
            403,
            "FORBIDDEN",
            "Only the contract owner or Procurement can record a renewal decision.",
        )

    locked_cycle = await _lock_cycle(db, cycle.id)
    check_expected_version(
        locked_cycle.version,
        expected_version,
        entity_label="ReviewCycle",
        error_code="STALE_REVIEW_CYCLE_VERSION",
    )

    if locked_cycle.purpose != ReviewCyclePurpose.RENEWAL:
        raise AppError(
            422,
            "INVALID_CYCLE_PURPOSE",
            "Renewal outcome can only be recorded on a RENEWAL review cycle.",
        )
    if locked_cycle.status != ReviewCycleStatus.APPROVED:
        raise AppError(
            409,
            "INVALID_STATUS",
            f"Renewal outcome requires an APPROVED review cycle (current: {locked_cycle.status.value}).",
        )
    if payload.decision == RenewalDecision.RENEW:
        supplier = await db.get(Supplier, contract.supplier_id)
        if supplier is not None and supplier.status == SupplierStatus.BLOCKED:
            raise AppError(
                422,
                "SUPPLIER_BLOCKED",
                "Cannot renew a contract for a blocked supplier. Choose Renegotiate or Terminate.",
            )
    if locked_cycle.renewal_decision is not None:
        raise AppError(
            409,
            "RENEWAL_ALREADY_DECIDED",
            "Renewal decision has already been recorded for this cycle.",
        )

    if actor.id in {s.reviewer_user_id for s in locked_cycle.steps}:
        await record_permission_denied(
            db,
            actor=actor,
            method=request_method,
            path=request_path,
            status_code=403,
            error_code="SELF_DECISION_NOT_ALLOWED",
            reason="A reviewer on this cycle cannot record the renewal outcome",
            entity_type="REVIEW_CYCLE",
            entity_id=locked_cycle.id,
            contract_id=contract.id,
        )
        raise AppError(
            403,
            "SELF_DECISION_NOT_ALLOWED",
            "A reviewer on this cycle cannot record the renewal outcome.",
        )

    cleaned_reason = payload.reason.strip()
    eff_expiry = payload.new_expiry_date or locked_cycle.proposed_expiry_date
    eff_notice = (
        payload.new_notice_period_days
        if payload.new_notice_period_days is not None
        else locked_cycle.proposed_notice_period_days
    )

    _apply_renewal_outcome_to_contract(
        contract,
        locked_cycle,
        decision=payload.decision,
        eff_expiry=eff_expiry,
        eff_notice=eff_notice,
        actor=actor,
    )

    locked_cycle.renewal_decision = payload.decision.value
    locked_cycle.renewal_decision_reason = cleaned_reason
    locked_cycle.renewal_decided_by = actor.id
    locked_cycle.renewal_decided_at = datetime.now(UTC)
    locked_cycle.new_expiry_date = eff_expiry if payload.decision == RenewalDecision.RENEW else None
    locked_cycle.new_notice_period_days = (
        eff_notice if payload.decision == RenewalDecision.RENEW else None
    )
    locked_cycle.version += 1
    contract.version += 1

    db.add(
        ReviewRoundEvent(
            cycle_id=locked_cycle.id,
            round_no=locked_cycle.current_round,
            event_type="RENEWAL_DECIDED",
            actor_user_id=actor.id,
            decision=payload.decision.value,
            reason=cleaned_reason,
            payload={
                "new_expiry_date": str(eff_expiry) if eff_expiry else None,
                "new_notice_period_days": eff_notice,
            },
        )
    )

    record_audit_event(
        db,
        entity_type="REVIEW_CYCLE",
        entity_id=locked_cycle.id,
        contract_id=contract.id,
        action=AuditAction.REVIEW_RENEWAL_DECIDED,
        actor_user_id=actor.id,
        details={
            "decision": payload.decision.value,
            "reason": cleaned_reason,
            "new_expiry_date": str(eff_expiry) if eff_expiry else None,
        },
    )

    if commit:
        await db.commit()
    else:
        await db.flush()
    return await _reload_cycle(db, locked_cycle.id)


async def record_notice_proof(
    db: AsyncSession,
    *,
    cycle: ReviewCycle,
    contract: Contract,
    payload: ReviewNoticeRequest,
    actor: User,
    expected_version: int | None,
    request_path: str,
    request_method: str,
    commit: bool = True,
) -> ReviewCycle:
    """Record notice-sent proof for a decided RENEWAL cycle (spec section 5, T5)."""
    await _require_owner_or_procurement_or_admin(
        db,
        contract,
        actor,
        method=request_method,
        path=request_path,
        action_label="record notice proof",
        entity_id=cycle.id,
    )

    locked_cycle = await _lock_cycle(db, cycle.id)
    check_expected_version(
        locked_cycle.version,
        expected_version,
        entity_label="ReviewCycle",
        error_code="STALE_REVIEW_CYCLE_VERSION",
    )

    if locked_cycle.purpose != ReviewCyclePurpose.RENEWAL or locked_cycle.renewal_decision is None:
        raise AppError(
            409,
            "INVALID_STATUS",
            "Notice proof can only be recorded after a renewal outcome decision.",
        )
    if locked_cycle.notice_sent_at is not None:
        raise AppError(
            409,
            "NOTICE_ALREADY_RECORDED",
            "Notice proof has already been recorded for this review cycle.",
        )

    cleaned_ref = payload.reference.strip()
    on_time = payload.sent_at.date() <= contract.notice_deadline
    locked_cycle.notice_sent_at = payload.sent_at
    locked_cycle.notice_method = payload.method.value
    locked_cycle.notice_reference = cleaned_ref
    locked_cycle.notice_on_time = on_time
    locked_cycle.version += 1

    contract.next_action_text = None
    contract.next_action_owner_id = None
    contract.version += 1

    db.add(
        ReviewRoundEvent(
            cycle_id=locked_cycle.id,
            round_no=locked_cycle.current_round,
            event_type="NOTICE_RECORDED",
            actor_user_id=actor.id,
            payload={
                "sent_at": payload.sent_at.isoformat(),
                "method": payload.method.value,
                "reference": cleaned_ref,
                "on_time": on_time,
            },
        )
    )

    record_audit_event(
        db,
        entity_type="REVIEW_CYCLE",
        entity_id=locked_cycle.id,
        contract_id=contract.id,
        action=AuditAction.REVIEW_NOTICE_RECORDED,
        actor_user_id=actor.id,
        details={
            "method": payload.method.value,
            "reference": cleaned_ref,
            "on_time": on_time,
        },
    )

    if commit:
        await db.commit()
    else:
        await db.flush()
    return await _reload_cycle(db, locked_cycle.id)


async def list_due_reviews(
    db: AsyncSession,
    actor: User,
    *,
    days: int = 90,
) -> list[DueReviewItemOut]:
    """Return visible contracts with notice_deadline within N days and their latest cycle state."""
    today = business_today()
    cutoff = today + timedelta(days=days)
    contracts = await repository.list_due_contracts_with_cycles(db, actor, today, cutoff)
    items: list[DueReviewItemOut] = []
    for contract, supplier_name in contracts:
        latest = await repository.get_latest_cycle_for_contract(db, contract.id)
        active_step = (
            next(
                (s for s in latest.steps if s.status == ReviewStepStatus.IN_REVIEW),
                None,
            )
            if latest
            else None
        )
        items.append(
            DueReviewItemOut(
                contract_id=contract.id,
                contract_ref=contract.contract_ref,
                title=contract.title,
                supplier_name=supplier_name,
                status=contract.status,
                expiry_date=contract.expiry_date,
                notice_deadline=contract.notice_deadline,
                days_to_notice=(contract.notice_deadline - today).days,
                cycle_id=latest.id if latest else None,
                cycle_purpose=latest.purpose if latest else None,
                cycle_status=latest.status if latest else None,
                renewal_decision=latest.renewal_decision if latest else None,
                active_step_role=active_step.role if active_step else None,
                active_step_due_date=active_step.due_date if active_step else None,
            )
        )
    return items

"""Business logic for the contract renewal workflow (CC-04)."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.buckets import business_today
from app.contracts.models import Contract
from app.core.audit import record_audit_event, record_permission_denied
from app.core.concurrency import check_expected_version
from app.core.enums import AuditAction, ContractStatus, RenewalCaseStatus, UserRole
from app.core.exceptions import AppError
from app.renewals import repository
from app.renewals.models import RenewalCase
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

    contract.next_action_text = "Renewal review"
    contract.next_action_owner_id = actor.id
    contract.version += 1

    record_audit_event(
        db,
        entity_type="RENEWAL_CASE",
        entity_id=case.id,
        contract_id=contract.id,
        action=AuditAction.RENEWAL_STARTED,
        actor_user_id=actor.id,
        details={"reason": cleaned_reason, "contract_ref": contract.contract_ref},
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

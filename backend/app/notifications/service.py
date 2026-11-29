"""Notification business rules: domain-event notifications and the simulated email channel.

Every notification is written twice behind one call: an in-app row (real) and a SIMULATED
email_log row (Q81 - no SMTP in V1). Both are deduplicated by (recipient, dedupe_key).
"""

from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.models import Contract, ContractApproval
from app.core.enums import ApprovalStatus
from app.notifications import repository
from app.users.models import User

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


async def notify_approvers_assigned(
    db: AsyncSession, contract: Contract, approvals: list[ContractApproval]
) -> None:
    """S2(a): newly assigned PENDING approvers are told a review is waiting for them."""
    pending = [a for a in approvals if a.status == ApprovalStatus.PENDING]
    users = await _active_users(db, (a.approver_user_id for a in pending))
    for approval in pending:
        recipient = users.get(approval.approver_user_id)
        if recipient is None:
            continue
        due = f" Due {approval.due_date.isoformat()}." if approval.due_date else ""
        await notify(
            db,
            recipient,
            contract=contract,
            event_type="APPROVAL_ASSIGNED",
            title=f"Review requested: {contract.contract_ref}",
            body=(
                f"You were assigned as {approval.approver_role.value.title()} reviewer for "
                f"{contract.contract_ref} – {contract.title}.{due}"
            ),
            dedupe_key=f"APPROVAL_ASSIGNED:{approval.id}",
        )


async def notify_contract_returned(
    db: AsyncSession,
    contract: Contract,
    approval: ContractApproval,
    actor: User,
    note: str | None,
) -> None:
    """S2(b): the contract owner is told a reviewer returned the contract."""
    users = await _active_users(db, [contract.owner_user_id])
    owner = users.get(contract.owner_user_id)
    if owner is None:
        return
    reason = f' Reason: "{note.strip()}"' if note and note.strip() else ""
    await notify(
        db,
        owner,
        contract=contract,
        event_type="CONTRACT_RETURNED",
        title=f"Returned: {contract.contract_ref}",
        body=(
            f"{actor.full_name} ({approval.approver_role.value.title()}) returned "
            f"{contract.contract_ref} – {contract.title}.{reason}"
        ),
        dedupe_key=f"CONTRACT_RETURNED:{approval.id}:{contract.version}",
    )

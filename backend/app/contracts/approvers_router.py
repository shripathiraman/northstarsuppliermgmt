"""Contract approvers routes."""

from fastapi import APIRouter, Depends, Header, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, require_role
from app.contracts import approver_service
from app.contracts.dependencies import valid_visible_contract
from app.contracts.models import Contract
from app.contracts.schemas import ApprovalDecisionRequest, ApprovalOut, ApproversPutRequest
from app.core.concurrency import (
    compute_request_hash,
    format_etag,
    parse_if_match,
    run_idempotent,
)
from app.core.database import get_db
from app.core.enums import UserRole
from app.users.models import User

router = APIRouter(prefix="/contracts/{contract_id}/approvers", tags=["Approvers"])
WRITE_ROLES = require_role(UserRole.PROCUREMENT, UserRole.ADMIN)


@router.get("", response_model=list[ApprovalOut])
async def get_contract_approvers(
    contract: Contract = Depends(valid_visible_contract),
) -> list[ApprovalOut]:
    """List approvers for a visible contract."""
    approvals = sorted(contract.approvals, key=lambda a: a.sequence)
    return [ApprovalOut.model_validate(a) for a in approvals]


@router.put("", response_model=list[ApprovalOut])
async def put_contract_approvers(
    payload: ApproversPutRequest,
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(WRITE_ROLES),
    contract: Contract = Depends(valid_visible_contract),
    db: AsyncSession = Depends(get_db),
):
    """Replace the approver list for a contract (PROCUREMENT, ADMIN)."""
    expected_version = parse_if_match(if_match)

    async def _exec():
        approvals = await approver_service.replace_approvers(
            db,
            contract.id,
            payload.approvers,
            current_user,
            expected_version=expected_version,
            commit=False,
        )
        contract_ver = await db.scalar(select(Contract.version).where(Contract.id == contract.id))
        headers = {"ETag": format_etag(int(contract_ver))} if contract_ver is not None else None
        return [ApprovalOut.model_validate(a) for a in approvals], headers

    return await run_idempotent(
        db,
        actor=current_user,
        method="PUT",
        path=f"/api/v1/contracts/{contract.id}/approvers",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(
            {"if_match": expected_version, "body": payload.model_dump(mode="json")}
        ),
        status_code=status.HTTP_200_OK,
        execute=_exec,
    )


@router.post("/decision", response_model=list[ApprovalOut])
async def decide_contract_approval(
    payload: ApprovalDecisionRequest,
    contract: Contract = Depends(valid_visible_contract),
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Record the signed-in approver's DONE or RETURNED decision."""
    expected_version = parse_if_match(if_match)

    async def _exec():
        approvals = await approver_service.submit_decision(
            db,
            contract_id=contract.id,
            decision=payload.decision,
            note=payload.note,
            actor=current_user,
            expected_version=expected_version,
            expected_version_id=payload.expected_version_id,
            commit=False,
        )
        contract_ver = await db.scalar(select(Contract.version).where(Contract.id == contract.id))
        headers = {"ETag": format_etag(int(contract_ver))} if contract_ver is not None else None
        return [ApprovalOut.model_validate(a) for a in approvals], headers

    return await run_idempotent(
        db,
        actor=current_user,
        method="POST",
        path=f"/api/v1/contracts/{contract.id}/approvers/decision",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(
            {"if_match": expected_version, "body": payload.model_dump(mode="json")}
        ),
        status_code=status.HTTP_200_OK,
        execute=_exec,
    )

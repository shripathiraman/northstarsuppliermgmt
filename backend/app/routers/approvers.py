"""Contract approvers routes."""

import uuid

from fastapi import APIRouter, Depends, Header, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_role
from app.db.session import get_db
from app.models.contract import Contract
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.contract import ApprovalDecisionRequest, ApprovalOut, ApproversPutRequest
from app.services import approver_service
from app.services.concurrency_service import (
    compute_request_hash,
    format_etag,
    parse_if_match,
    run_idempotent,
)

router = APIRouter(prefix="/contracts/{contract_id}/approvers", tags=["Approvers"])
WRITE_ROLES = require_role(UserRole.PROCUREMENT, UserRole.ADMIN)


@router.get("", response_model=list[ApprovalOut])
def get_contract_approvers(
    contract_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ApprovalOut]:
    """List approvers for a visible contract."""
    approvals = approver_service.list_approvers(db, contract_id, current_user)
    return [ApprovalOut.model_validate(a) for a in approvals]


@router.put("", response_model=list[ApprovalOut])
def put_contract_approvers(
    contract_id: uuid.UUID,
    payload: ApproversPutRequest,
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(WRITE_ROLES),
    db: Session = Depends(get_db),
):
    """Replace the approver list for a contract (PROCUREMENT, ADMIN)."""
    expected_version = parse_if_match(if_match)

    def _exec():
        approvals = approver_service.replace_approvers(
            db,
            contract_id,
            payload.approvers,
            current_user,
            expected_version=expected_version,
            commit=False,
        )
        contract_ver = db.scalar(select(Contract.version).where(Contract.id == contract_id))
        headers = {"ETag": format_etag(int(contract_ver))} if contract_ver is not None else None
        return [ApprovalOut.model_validate(a) for a in approvals], headers

    return run_idempotent(
        db,
        actor=current_user,
        method="PUT",
        path=f"/api/v1/contracts/{contract_id}/approvers",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(
            {"if_match": expected_version, "body": payload.model_dump(mode="json")}
        ),
        status_code=status.HTTP_200_OK,
        execute=_exec,
    )


@router.post("/decision", response_model=list[ApprovalOut])
def decide_contract_approval(
    contract_id: uuid.UUID,
    payload: ApprovalDecisionRequest,
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Record the signed-in approver's DONE or RETURNED decision."""
    expected_version = parse_if_match(if_match)

    def _exec():
        approvals = approver_service.submit_decision(
            db,
            contract_id=contract_id,
            decision=payload.decision,
            note=payload.note,
            actor=current_user,
            expected_version=expected_version,
            expected_version_id=payload.expected_version_id,
            commit=False,
        )
        contract_ver = db.scalar(select(Contract.version).where(Contract.id == contract_id))
        headers = {"ETag": format_etag(int(contract_ver))} if contract_ver is not None else None
        return [ApprovalOut.model_validate(a) for a in approvals], headers

    return run_idempotent(
        db,
        actor=current_user,
        method="POST",
        path=f"/api/v1/contracts/{contract_id}/approvers/decision",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(
            {"if_match": expected_version, "body": payload.model_dump(mode="json")}
        ),
        status_code=status.HTTP_200_OK,
        execute=_exec,
    )

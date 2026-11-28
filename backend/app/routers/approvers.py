"""Contract approvers routes."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_role
from app.db.session import get_db
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.contract import ApprovalDecisionRequest, ApprovalOut, ApproversPutRequest
from app.services import approver_service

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
    current_user: User = Depends(WRITE_ROLES),
    db: Session = Depends(get_db),
) -> list[ApprovalOut]:
    """Replace the approver list for a contract (PROCUREMENT, ADMIN)."""
    approvals = approver_service.replace_approvers(
        db, contract_id, payload.approvers, current_user
    )
    return [ApprovalOut.model_validate(a) for a in approvals]


@router.post("/decision", response_model=list[ApprovalOut])
def decide_contract_approval(
    contract_id: uuid.UUID,
    payload: ApprovalDecisionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ApprovalOut]:
    """Record the signed-in approver's DONE or RETURNED decision."""
    approvals = approver_service.submit_decision(
        db,
        contract_id=contract_id,
        decision=payload.decision,
        note=payload.note,
        actor=current_user,
    )
    return [ApprovalOut.model_validate(a) for a in approvals]

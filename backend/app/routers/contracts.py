"""Contract list, registration, detail, update, and activity routes."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_role
from app.db.session import get_db
from app.models.enums import UserRole
from app.models.user import User
from app.repositories.contract_repository import list_visible_contracts
from app.schemas.common import PaginatedResponse
from app.schemas.contract import (
    ActivityEventOut,
    BucketFilter,
    ContractCreate,
    ContractDetailOut,
    ContractListItemOut,
    ContractUpdate,
)
from app.services import contract_service
from app.services.bucket_service import business_today

router = APIRouter(prefix="/contracts", tags=["Contracts", "Workspace"])
WRITE_ROLES = require_role(UserRole.PROCUREMENT, UserRole.ADMIN)


@router.get("", response_model=PaginatedResponse[ContractListItemOut])
def list_contracts(
    q: str | None = Query(default=None, min_length=2),
    bucket: BucketFilter | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ContractListItemOut]:
    """List or search visible contracts sorted by nearest notice deadline."""
    today = business_today()
    rows, total = list_visible_contracts(
        db, current_user, today, q=q, bucket=bucket, page=page, size=size
    )
    return PaginatedResponse[ContractListItemOut](
        items=[ContractListItemOut(**row) for row in rows],
        page=page,
        size=size,
        total=total,
    )


@router.post("", response_model=ContractDetailOut, status_code=status.HTTP_201_CREATED)
def create_contract(
    payload: ContractCreate,
    current_user: User = Depends(WRITE_ROLES),
    db: Session = Depends(get_db),
) -> ContractDetailOut:
    """Register a contract (PROCUREMENT, ADMIN)."""
    return contract_service.create_contract(db, payload, current_user)


@router.get("/{contract_id}", response_model=ContractDetailOut)
def get_contract(
    contract_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ContractDetailOut:
    """Get full contract detail (404 if missing or not visible)."""
    return contract_service.get_contract_detail(db, contract_id, current_user)


@router.patch("/{contract_id}", response_model=ContractDetailOut)
def update_contract(
    contract_id: uuid.UUID,
    payload: ContractUpdate,
    current_user: User = Depends(WRITE_ROLES),
    db: Session = Depends(get_db),
) -> ContractDetailOut:
    """Partially update a contract (PROCUREMENT, ADMIN)."""
    return contract_service.update_contract(db, contract_id, payload, current_user)


@router.get("/{contract_id}/activity", response_model=list[ActivityEventOut])
def get_contract_activity(
    contract_id: uuid.UUID,
    limit: int = Query(default=10, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ActivityEventOut]:
    """Return recent audit events for a visible contract."""
    return contract_service.list_contract_activity(db, contract_id, current_user, limit=limit)

"""Contract list, registration, detail, update, and activity routes."""

import uuid

from fastapi import APIRouter, Depends, Header, Query, Response, status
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
from app.services.concurrency_service import (
    compute_request_hash,
    format_etag,
    parse_if_match,
    run_idempotent,
)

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
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(WRITE_ROLES),
    db: Session = Depends(get_db),
):
    """Register a contract (PROCUREMENT, ADMIN)."""

    def _exec():
        detail = contract_service.create_contract(db, payload, current_user, commit=False)
        return detail, {"ETag": format_etag(detail.version)}

    return run_idempotent(
        db,
        actor=current_user,
        method="POST",
        path="/api/v1/contracts",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(payload.model_dump(mode="json")),
        status_code=status.HTTP_201_CREATED,
        execute=_exec,
    )


@router.get("/{contract_id}", response_model=ContractDetailOut)
def get_contract(
    contract_id: uuid.UUID,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ContractDetailOut:
    """Get full contract detail (404 if missing or not visible)."""
    detail = contract_service.get_contract_detail(db, contract_id, current_user)
    response.headers["ETag"] = format_etag(detail.version)
    return detail


@router.patch("/{contract_id}", response_model=ContractDetailOut)
def update_contract(
    contract_id: uuid.UUID,
    payload: ContractUpdate,
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(WRITE_ROLES),
    db: Session = Depends(get_db),
):
    """Partially update a contract (PROCUREMENT, ADMIN)."""
    expected_version = parse_if_match(if_match)

    def _exec():
        detail = contract_service.update_contract(
            db,
            contract_id,
            payload,
            current_user,
            expected_version=expected_version,
            commit=False,
        )
        return detail, {"ETag": format_etag(detail.version)}

    return run_idempotent(
        db,
        actor=current_user,
        method="PATCH",
        path=f"/api/v1/contracts/{contract_id}",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(
            {
                "if_match": expected_version,
                "body": payload.model_dump(mode="json", exclude_unset=True),
            }
        ),
        status_code=status.HTTP_200_OK,
        execute=_exec,
    )


@router.get("/{contract_id}/activity", response_model=list[ActivityEventOut])
def get_contract_activity(
    contract_id: uuid.UUID,
    limit: int = Query(default=10, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ActivityEventOut]:
    """Return recent audit events for a visible contract."""
    return contract_service.list_contract_activity(db, contract_id, current_user, limit=limit)

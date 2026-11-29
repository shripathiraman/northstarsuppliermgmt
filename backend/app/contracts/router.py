"""Contract list, registration, detail, update, and activity routes."""

import uuid

from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, require_role
from app.contracts import service as contract_service
from app.contracts.buckets import business_today
from app.contracts.dependencies import valid_visible_contract
from app.contracts.models import Contract
from app.contracts.repository import find_possible_duplicates, list_visible_contracts
from app.contracts.schemas import (
    ActivityEventOut,
    BucketFilter,
    ContractCreate,
    ContractDetailOut,
    ContractListItemOut,
    ContractUpdate,
    DuplicateCandidateOut,
)
from app.core.concurrency import (
    compute_request_hash,
    format_etag,
    parse_if_match,
    run_idempotent,
)
from app.core.database import get_db
from app.core.enums import ContractType, UserRole
from app.core.schemas import PaginatedResponse
from app.users.models import User

router = APIRouter(prefix="/contracts", tags=["Contracts", "Workspace"])
WRITE_ROLES = require_role(UserRole.PROCUREMENT, UserRole.ADMIN)


@router.get("", response_model=PaginatedResponse[ContractListItemOut])
async def list_contracts(
    q: str | None = Query(default=None, min_length=2),
    bucket: BucketFilter | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ContractListItemOut]:
    """List or search visible contracts sorted by nearest notice deadline."""
    today = business_today()
    rows, total = await list_visible_contracts(
        db, current_user, today, q=q, bucket=bucket, page=page, size=size
    )
    return PaginatedResponse[ContractListItemOut](
        items=[ContractListItemOut(**row) for row in rows],
        page=page,
        size=size,
        total=total,
    )


@router.get("/duplicate-check", response_model=list[DuplicateCandidateOut])
async def duplicate_check(
    supplier_id: uuid.UUID,
    contract_type: ContractType | None = None,
    title: str | None = Query(default=None, max_length=200),
    current_user: User = Depends(WRITE_ROLES),
    db: AsyncSession = Depends(get_db),
) -> list[DuplicateCandidateOut]:
    """Warn-only check before creating a contract (PROCUREMENT, ADMIN)."""
    rows = await find_possible_duplicates(
        db,
        current_user,
        business_today(),
        supplier_id=supplier_id,
        contract_type=contract_type.value if contract_type else None,
        title=title,
    )
    return [DuplicateCandidateOut(**row) for row in rows]


@router.post("", response_model=ContractDetailOut, status_code=status.HTTP_201_CREATED)
async def create_contract(
    payload: ContractCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(WRITE_ROLES),
    db: AsyncSession = Depends(get_db),
):
    """Register a contract (PROCUREMENT, ADMIN)."""

    async def _exec():
        detail = await contract_service.create_contract(db, payload, current_user, commit=False)
        return detail, {"ETag": format_etag(detail.version)}

    return await run_idempotent(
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
async def get_contract(
    response: Response,
    contract: Contract = Depends(valid_visible_contract),
    current_user: User = Depends(get_current_user),
) -> ContractDetailOut:
    """Get full contract detail (404 if missing or not visible)."""
    detail = contract_service.build_contract_detail(contract, current_user, business_today())
    response.headers["ETag"] = format_etag(detail.version)
    return detail


@router.patch("/{contract_id}", response_model=ContractDetailOut)
async def update_contract(
    payload: ContractUpdate,
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(WRITE_ROLES),
    contract: Contract = Depends(valid_visible_contract),
    db: AsyncSession = Depends(get_db),
):
    """Partially update a contract (PROCUREMENT, ADMIN)."""
    expected_version = parse_if_match(if_match)

    async def _exec():
        detail = await contract_service.update_contract(
            db,
            contract.id,
            payload,
            current_user,
            expected_version=expected_version,
            commit=False,
        )
        return detail, {"ETag": format_etag(detail.version)}

    return await run_idempotent(
        db,
        actor=current_user,
        method="PATCH",
        path=f"/api/v1/contracts/{contract.id}",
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


@router.post("/{contract_id}/submit", response_model=ContractDetailOut)
async def submit_contract_for_review(
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(WRITE_ROLES),
    contract: Contract = Depends(valid_visible_contract),
    db: AsyncSession = Depends(get_db),
):
    """Submit a DRAFT contract for review (PROCUREMENT, ADMIN)."""
    expected_version = parse_if_match(if_match)

    async def _exec():
        detail = await contract_service.submit_for_review(
            db,
            contract.id,
            current_user,
            expected_version=expected_version,
            commit=False,
        )
        return detail, {"ETag": format_etag(detail.version)}

    return await run_idempotent(
        db,
        actor=current_user,
        method="POST",
        path=f"/api/v1/contracts/{contract.id}/submit",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash({"if_match": expected_version}),
        status_code=status.HTTP_200_OK,
        execute=_exec,
    )


@router.get("/{contract_id}/activity", response_model=list[ActivityEventOut])
async def get_contract_activity(
    limit: int = Query(default=10, ge=1, le=100),
    contract: Contract = Depends(valid_visible_contract),
    db: AsyncSession = Depends(get_db),
) -> list[ActivityEventOut]:
    """Return recent audit events for a visible contract."""
    return await contract_service.list_contract_activity(db, contract.id, limit=limit)

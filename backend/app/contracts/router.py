"""Contract list, registration, detail, update, and activity routes."""

import csv
import io
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, require_role
from app.contracts import service as contract_service
from app.contracts.buckets import business_today
from app.contracts.dependencies import valid_visible_contract
from app.contracts.models import Contract
from app.contracts.repository import (
    export_visible_contracts,
    find_possible_duplicates,
    list_contract_amendments,
    list_visible_contracts,
)
from app.contracts.schemas import (
    ActivityEventOut,
    AmendmentRegisterItemOut,
    BucketFilter,
    ContractCreate,
    ContractDetailOut,
    ContractListItemOut,
    ContractUpdate,
    DuplicateCandidateOut,
)
from app.core.audit import record_audit_event
from app.core.concurrency import (
    compute_request_hash,
    format_etag,
    parse_if_match,
    run_idempotent,
)
from app.core.database import get_db
from app.core.enums import AuditAction, ContractCategory, ContractStatus, ContractType, UserRole
from app.core.schemas import PaginatedResponse
from app.users.models import User

router = APIRouter(prefix="/contracts", tags=["Contracts", "Workspace"])
WRITE_ROLES = require_role(UserRole.PROCUREMENT, UserRole.ADMIN)


def _csv_safe(value: object) -> str:
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in ("=", "+", "@"):
        return f"'{text}"
    return text


@router.get("", response_model=PaginatedResponse[ContractListItemOut])
async def list_contracts(
    q: str | None = Query(default=None, min_length=2),
    bucket: BucketFilter | None = Query(default=None),
    status_filter: list[ContractStatus] | None = Query(default=None, alias="status"),
    category: list[ContractCategory] | None = Query(default=None),
    supplier_id: uuid.UUID | None = Query(default=None),
    owner_id: uuid.UUID | None = Query(default=None),
    mine: bool = Query(default=False),
    value_min: Decimal | None = Query(default=None, ge=0),
    value_max: Decimal | None = Query(default=None, ge=0),
    sort: str = Query(default="notice_deadline"),
    order: str = Query(default="asc"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ContractListItemOut]:
    """List or search visible contracts with filters and sorting."""
    today = business_today()
    rows, total = await list_visible_contracts(
        db,
        current_user,
        today,
        q=q,
        bucket=bucket,
        status=status_filter,
        category=category,
        supplier_id=supplier_id,
        owner_id=owner_id,
        mine=mine,
        value_min=value_min,
        value_max=value_max,
        sort=sort,
        order=order,
        page=page,
        size=size,
    )
    return PaginatedResponse[ContractListItemOut](
        items=[ContractListItemOut(**row) for row in rows],
        page=page,
        size=size,
        total=total,
    )


@router.get("/export.csv")
async def export_contracts_csv(
    q: str | None = Query(default=None, min_length=2),
    bucket: BucketFilter | None = Query(default=None),
    status_filter: list[ContractStatus] | None = Query(default=None, alias="status"),
    category: list[ContractCategory] | None = Query(default=None),
    supplier_id: uuid.UUID | None = Query(default=None),
    owner_id: uuid.UUID | None = Query(default=None),
    mine: bool = Query(default=False),
    value_min: Decimal | None = Query(default=None, ge=0),
    value_max: Decimal | None = Query(default=None, ge=0),
    sort: str = Query(default="notice_deadline"),
    order: str = Query(default="asc"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Export filtered visible contracts as UTF-8 BOM CSV (max 5,000 rows), audited."""
    today = business_today()
    rows = await export_visible_contracts(
        db,
        current_user,
        today,
        q=q,
        bucket=bucket,
        status=status_filter,
        category=category,
        supplier_id=supplier_id,
        owner_id=owner_id,
        mine=mine,
        value_min=value_min,
        value_max=value_max,
        sort=sort,
        order=order,
    )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Ref",
            "Title",
            "Supplier Code",
            "Supplier",
            "Category",
            "Type",
            "Status",
            "Owner",
            "Start",
            "Expiry",
            "Notice Deadline",
            "Days to Notice",
            "Value",
            "Currency",
            "Auto-Renewal",
            "Next Action",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                r["contract_ref"],
                _csv_safe(r["title"]),
                r["supplier_code"],
                _csv_safe(r["supplier_name"]),
                r["category"].value if hasattr(r["category"], "value") else r["category"],
                (
                    r["contract_type"].value
                    if hasattr(r["contract_type"], "value")
                    else r["contract_type"]
                ),
                r["status"].value if hasattr(r["status"], "value") else r["status"],
                _csv_safe(r["owner_name"]),
                r["start_date"].isoformat() if r["start_date"] else "",
                r["expiry_date"].isoformat() if r["expiry_date"] else "",
                r["notice_deadline"].isoformat() if r["notice_deadline"] else "",
                r["days_to_notice"],
                str(r["value"]) if r["value"] is not None else "",
                r["currency"],
                "Yes" if r["auto_renewal"] else "No",
                _csv_safe(r["next_action_text"]),
            ]
        )

    record_audit_event(
        db,
        entity_type="CONTRACT",
        entity_id=current_user.id,
        action=AuditAction.CONTRACTS_EXPORTED,
        actor_user_id=current_user.id,
        details={
            "row_count": len(rows),
            "filters": {
                "q": q,
                "bucket": bucket,
                "status": [s.value for s in status_filter] if status_filter else None,
                "category": [c.value for c in category] if category else None,
                "supplier_id": str(supplier_id) if supplier_id else None,
                "owner_id": str(owner_id) if owner_id else None,
                "mine": mine,
                "value_min": str(value_min) if value_min is not None else None,
                "value_max": str(value_max) if value_max is not None else None,
                "sort": sort,
                "order": order,
            },
        },
    )
    await db.commit()

    payload = ("\ufeff" + buf.getvalue()).encode("utf-8")
    return Response(
        content=payload,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="contracts-export.csv"'},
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


@router.get("/{contract_id}/activity", response_model=list[ActivityEventOut])
async def get_contract_activity(
    limit: int = Query(default=10, ge=1, le=100),
    contract: Contract = Depends(valid_visible_contract),
    db: AsyncSession = Depends(get_db),
) -> list[ActivityEventOut]:
    """Return recent audit events for a visible contract."""
    return await contract_service.list_contract_activity(db, contract.id, limit=limit)


@router.get("/{contract_id}/amendments", response_model=list[AmendmentRegisterItemOut])
async def get_contract_amendments(
    contract: Contract = Depends(valid_visible_contract),
    db: AsyncSession = Depends(get_db),
) -> list[AmendmentRegisterItemOut]:
    """Return read-only amendment register built from approved AMENDMENT review cycles."""
    items = await list_contract_amendments(db, contract.id)
    return [AmendmentRegisterItemOut.model_validate(item) for item in items]

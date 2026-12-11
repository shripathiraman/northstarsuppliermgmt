"""Supplier management routes."""

import uuid

from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, require_role
from app.contracts.schemas import ActivityEventOut, ContractListItemOut
from app.core.concurrency import (
    compute_request_hash,
    format_etag,
    parse_if_match,
    run_idempotent,
)
from app.core.database import get_db
from app.core.enums import SupplierRisk, SupplierStatus, UserRole
from app.core.schemas import PaginatedResponse
from app.suppliers import service as supplier_service
from app.suppliers.dependencies import valid_supplier_id
from app.suppliers.models import Supplier
from app.suppliers.schemas import (
    SupplierCreate,
    SupplierOut,
    SupplierOverviewOut,
    SupplierStatusChange,
    SupplierUpdate,
)
from app.users.models import User

SupplierOverviewOut.model_rebuild(
    _types_namespace={"ContractListItemOut": ContractListItemOut}
)

router = APIRouter(prefix="/suppliers", tags=["Suppliers"])
WRITE_ROLES = require_role(UserRole.PROCUREMENT, UserRole.ADMIN)


@router.get("", response_model=PaginatedResponse[SupplierOut])
async def list_suppliers(
    q: str | None = Query(default=None),
    status_filter: SupplierStatus | None = Query(default=None, alias="status"),
    risk: SupplierRisk | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[SupplierOut]:
    """List or search suppliers with visibility-safe contract counts."""
    items, total = await supplier_service.list_suppliers(
        db, current_user, q=q, status=status_filter, risk=risk, page=page, size=size
    )
    return PaginatedResponse[SupplierOut](
        items=items,
        page=page,
        size=size,
        total=total,
    )


@router.post("", response_model=SupplierOut, status_code=status.HTTP_201_CREATED)
async def create_supplier(
    payload: SupplierCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(WRITE_ROLES),
    db: AsyncSession = Depends(get_db),
):
    """Register a new supplier (PROCUREMENT, ADMIN)."""

    async def _exec():
        supplier = await supplier_service.create_supplier(db, payload, current_user, commit=False)
        out = SupplierOut.model_validate(supplier)
        return out, {"ETag": format_etag(out.version)}

    return await run_idempotent(
        db,
        actor=current_user,
        method="POST",
        path="/api/v1/suppliers",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(payload.model_dump(mode="json")),
        status_code=status.HTTP_201_CREATED,
        execute=_exec,
    )


@router.get("/{supplier_id}", response_model=SupplierOut)
async def get_supplier(
    response: Response,
    supplier: Supplier = Depends(valid_supplier_id),
) -> SupplierOut:
    """Fetch a single supplier by ID."""
    out = SupplierOut.model_validate(supplier)
    response.headers["ETag"] = format_etag(out.version)
    return out


@router.get("/{supplier_id}/overview", response_model=SupplierOverviewOut)
async def get_supplier_overview(
    response: Response,
    supplier: Supplier = Depends(valid_supplier_id),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SupplierOverviewOut:
    """Fetch Supplier 360 overview with visibility-safe contracts and KPI totals."""
    overview = await supplier_service.get_supplier_overview(db, supplier, current_user)
    response.headers["ETag"] = format_etag(overview.supplier.version)
    return overview


@router.get("/{supplier_id}/activity", response_model=PaginatedResponse[ActivityEventOut])
async def get_supplier_activity(
    supplier: Supplier = Depends(valid_supplier_id),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ActivityEventOut]:
    """Fetch newest-first audit activity events for a supplier."""
    items, total = await supplier_service.list_supplier_activity(
        db, supplier.id, page=page, size=size
    )
    return PaginatedResponse[ActivityEventOut](
        items=items,
        page=page,
        size=size,
        total=total,
    )


@router.patch("/{supplier_id}", response_model=SupplierOut)
async def update_supplier(
    supplier_id: uuid.UUID,
    payload: SupplierUpdate,
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(WRITE_ROLES),
    db: AsyncSession = Depends(get_db),
):
    """Update or deactivate a supplier (PROCUREMENT, ADMIN)."""
    expected_version = parse_if_match(if_match)

    async def _exec():
        supplier = await supplier_service.update_supplier(
            db,
            supplier_id,
            payload,
            current_user,
            expected_version=expected_version,
            commit=False,
        )
        out = SupplierOut.model_validate(supplier)
        return out, {"ETag": format_etag(out.version)}

    return await run_idempotent(
        db,
        actor=current_user,
        method="PATCH",
        path=f"/api/v1/suppliers/{supplier_id}",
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


@router.post("/{supplier_id}/status", response_model=SupplierOut)
async def change_supplier_status(
    supplier_id: uuid.UUID,
    payload: SupplierStatusChange,
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(WRITE_ROLES),
    db: AsyncSession = Depends(get_db),
):
    """Transition a supplier's lifecycle status (PROCUREMENT, ADMIN)."""
    expected_version = parse_if_match(if_match)

    async def _exec():
        supplier = await supplier_service.change_supplier_status(
            db,
            supplier_id,
            payload,
            current_user,
            expected_version=expected_version,
            commit=False,
        )
        out = SupplierOut.model_validate(supplier)
        return out, {"ETag": format_etag(out.version)}

    return await run_idempotent(
        db,
        actor=current_user,
        method="POST",
        path=f"/api/v1/suppliers/{supplier_id}/status",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(
            {
                "if_match": expected_version,
                "body": payload.model_dump(mode="json"),
            }
        ),
        status_code=status.HTTP_200_OK,
        execute=_exec,
    )

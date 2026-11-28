"""Supplier management routes."""

import uuid

from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_role
from app.db.session import get_db
from app.models.enums import SupplierStatus, UserRole
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.supplier import SupplierCreate, SupplierOut, SupplierUpdate
from app.services import supplier_service
from app.services.concurrency_service import (
    compute_request_hash,
    format_etag,
    parse_if_match,
    run_idempotent,
)

router = APIRouter(prefix="/suppliers", tags=["Suppliers"])
WRITE_ROLES = require_role(UserRole.PROCUREMENT, UserRole.ADMIN)


@router.get("", response_model=PaginatedResponse[SupplierOut])
def list_suppliers(
    q: str | None = Query(default=None),
    status_filter: SupplierStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=25, ge=1, le=100),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[SupplierOut]:
    """List or search suppliers."""
    items, total = supplier_service.list_suppliers(
        db, q=q, status=status_filter, page=page, size=size
    )
    return PaginatedResponse[SupplierOut](
        items=[SupplierOut.model_validate(s) for s in items],
        page=page,
        size=size,
        total=total,
    )


@router.post("", response_model=SupplierOut, status_code=status.HTTP_201_CREATED)
def create_supplier(
    payload: SupplierCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(WRITE_ROLES),
    db: Session = Depends(get_db),
):
    """Register a new supplier (PROCUREMENT, ADMIN)."""

    def _exec():
        supplier = supplier_service.create_supplier(db, payload, current_user, commit=False)
        out = SupplierOut.model_validate(supplier)
        return out, {"ETag": format_etag(out.version)}

    return run_idempotent(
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
def get_supplier(
    supplier_id: uuid.UUID,
    response: Response,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SupplierOut:
    """Fetch a single supplier by ID."""
    out = SupplierOut.model_validate(supplier_service.get_supplier(db, supplier_id))
    response.headers["ETag"] = format_etag(out.version)
    return out


@router.patch("/{supplier_id}", response_model=SupplierOut)
def update_supplier(
    supplier_id: uuid.UUID,
    payload: SupplierUpdate,
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(WRITE_ROLES),
    db: Session = Depends(get_db),
):
    """Update or deactivate a supplier (PROCUREMENT, ADMIN)."""
    expected_version = parse_if_match(if_match)

    def _exec():
        supplier = supplier_service.update_supplier(
            db,
            supplier_id,
            payload,
            current_user,
            expected_version=expected_version,
            commit=False,
        )
        out = SupplierOut.model_validate(supplier)
        return out, {"ETag": format_etag(out.version)}

    return run_idempotent(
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

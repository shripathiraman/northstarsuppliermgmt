from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.auth.dependencies import require_role
from backend.app.database import get_db_session
from backend.app.errors import ApiError
from backend.app.models.supplier import Supplier
from backend.app.schemas.auth import UserRole
from backend.app.schemas.supplier import (
    SupplierCreate,
    SupplierPage,
    SupplierResponse,
    SupplierStatus,
    SupplierUpdate,
)
from backend.app.services.reference_service import next_supplier_code

router = APIRouter(prefix="/suppliers", tags=["Suppliers"])
_WRITE_ROLES = (UserRole.PROCUREMENT, UserRole.ADMIN)


def _search_pattern(query: str) -> str:
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _supplier_conflict(error: IntegrityError) -> ApiError | None:
    constraint_name = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
    if constraint_name == "uq_suppliers_name_country_ci":
        return ApiError(
            409,
            "SUPPLIER_DUPLICATE",
            "A supplier with this name already exists in this country.",
        )
    if constraint_name == "suppliers_erp_reference_key":
        return ApiError(
            409,
            "ERP_REFERENCE_DUPLICATE",
            "This ERP reference is already used by another supplier.",
        )
    if constraint_name == "suppliers_supplier_code_key":
        return ApiError(409, "SUPPLIER_CODE_CONFLICT", "The generated supplier code conflicts.")
    return None


async def _raise_if_duplicate(
    session: AsyncSession,
    supplier: Supplier,
    excluding_id: UUID | None = None,
) -> None:
    duplicate_name = select(Supplier.id).where(
        func.lower(Supplier.name) == supplier.name.lower(),
        Supplier.country == supplier.country,
    )
    duplicate_erp = select(Supplier.id).where(
        Supplier.erp_reference == supplier.erp_reference,
        Supplier.erp_reference.is_not(None),
    )
    if excluding_id is not None:
        duplicate_name = duplicate_name.where(Supplier.id != excluding_id)
        duplicate_erp = duplicate_erp.where(Supplier.id != excluding_id)

    if await session.scalar(duplicate_name.limit(1)) is not None:
        raise ApiError(
            409,
            "SUPPLIER_DUPLICATE",
            f"A supplier with this name already exists in {supplier.country}.",
        )
    if supplier.erp_reference is not None and await session.scalar(duplicate_erp.limit(1)):
        raise ApiError(
            409,
            "ERP_REFERENCE_DUPLICATE",
            "This ERP reference is already used by another supplier.",
        )


@router.post(
    "",
    response_model=SupplierResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_role(*_WRITE_ROLES))],
)
async def create_supplier(
    request: SupplierCreate,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SupplierResponse:
    supplier = Supplier(
        supplier_code=await next_supplier_code(session),
        **request.model_dump(),
    )
    await _raise_if_duplicate(session, supplier)

    session.add(supplier)
    try:
        await session.commit()
        await session.refresh(supplier)
    except IntegrityError as error:
        await session.rollback()
        conflict = _supplier_conflict(error)
        if conflict is not None:
            raise conflict from error
        raise
    return SupplierResponse.model_validate(supplier)


@router.get("", response_model=SupplierPage)
async def list_suppliers(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    q: str | None = Query(default=None, max_length=100),
    supplier_status: Annotated[
        SupplierStatus | None,
        Query(alias="status"),
    ] = None,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=25, ge=1, le=100),
) -> SupplierPage:
    filters = []
    if q is not None and q.strip():
        pattern = _search_pattern(q.strip().lower())
        filters.append(
            or_(
                func.lower(Supplier.name).like(pattern, escape="\\"),
                func.lower(Supplier.supplier_code).like(pattern, escape="\\"),
            )
        )
    if supplier_status is not None:
        filters.append(Supplier.status == supplier_status.value)

    total = await session.scalar(select(func.count()).select_from(Supplier).where(*filters)) or 0
    suppliers = await session.scalars(
        select(Supplier)
        .where(*filters)
        .order_by(Supplier.name, Supplier.id)
        .offset((page - 1) * size)
        .limit(size)
    )
    return SupplierPage(
        items=[SupplierResponse.model_validate(item) for item in suppliers.all()],
        page=page,
        size=size,
        total=total,
    )


@router.get("/{supplier_id}", response_model=SupplierResponse)
async def get_supplier(
    supplier_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SupplierResponse:
    supplier = await session.get(Supplier, supplier_id)
    if supplier is None:
        raise ApiError(404, "SUPPLIER_NOT_FOUND", "Supplier was not found.")
    return SupplierResponse.model_validate(supplier)


@router.patch(
    "/{supplier_id}",
    response_model=SupplierResponse,
    dependencies=[Depends(require_role(*_WRITE_ROLES))],
)
async def update_supplier(
    supplier_id: UUID,
    request: SupplierUpdate,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SupplierResponse:
    supplier = await session.get(Supplier, supplier_id)
    if supplier is None:
        raise ApiError(404, "SUPPLIER_NOT_FOUND", "Supplier was not found.")

    changes = request.model_dump(exclude_unset=True)
    if "status" in changes and changes["status"] is not None:
        changes["status"] = changes["status"].value
    for field, value in changes.items():
        setattr(supplier, field, value)
    supplier.updated_at = func.now()

    await _raise_if_duplicate(session, supplier, excluding_id=supplier.id)
    try:
        await session.commit()
        await session.refresh(supplier)
    except IntegrityError as error:
        await session.rollback()
        conflict = _supplier_conflict(error)
        if conflict is not None:
            raise conflict from error
        raise
    return SupplierResponse.model_validate(supplier)

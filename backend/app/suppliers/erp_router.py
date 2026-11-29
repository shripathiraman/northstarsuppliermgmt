"""Simulated ERP supplier lookup routes (PROCUREMENT, ADMIN)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_role
from app.core.database import get_db
from app.core.enums import UserRole
from app.core.exceptions import AppError
from app.suppliers.erp import ErpSupplier, ErpSupplierAdapter, get_erp_adapter
from app.suppliers.models import Supplier
from app.suppliers.schemas import ErpSupplierOut
from app.users.models import User

router = APIRouter(prefix="/erp", tags=["ERP (simulated)"])
WRITE_ROLES = require_role(UserRole.PROCUREMENT, UserRole.ADMIN)


async def _with_registration(db: AsyncSession, records: list[ErpSupplier]) -> list[ErpSupplierOut]:
    refs = [r.erp_reference for r in records]
    registered = (
        dict(
            (
                await db.execute(
                    select(Supplier.erp_reference, Supplier.supplier_code).where(
                        Supplier.erp_reference.in_(refs)
                    )
                )
            ).all()
        )
        if refs
        else {}
    )
    return [
        ErpSupplierOut(
            erp_reference=r.erp_reference,
            name=r.name,
            country=r.country,
            category=r.category,
            contact_name=r.contact_name,
            contact_email=r.contact_email,
            already_registered=r.erp_reference in registered,
            supplier_code=registered.get(r.erp_reference),
        )
        for r in records
    ]


@router.get("/suppliers", response_model=list[ErpSupplierOut])
async def search_erp_suppliers(
    q: str = Query(default="", max_length=100),
    _: User = Depends(WRITE_ROLES),
    adapter: ErpSupplierAdapter = Depends(get_erp_adapter),
    db: AsyncSession = Depends(get_db),
) -> list[ErpSupplierOut]:
    """Search the ERP supplier master by name or ERP reference."""
    return await _with_registration(db, adapter.search(q))


@router.get("/suppliers/{erp_reference}", response_model=ErpSupplierOut)
async def get_erp_supplier(
    erp_reference: str,
    _: User = Depends(WRITE_ROLES),
    adapter: ErpSupplierAdapter = Depends(get_erp_adapter),
    db: AsyncSession = Depends(get_db),
) -> ErpSupplierOut:
    """Fetch one ERP supplier record."""
    record = adapter.get(erp_reference)
    if record is None:
        raise AppError(404, "ERP_REFERENCE_NOT_FOUND", "This ERP reference does not exist.")
    return (await _with_registration(db, [record]))[0]

"""Supplier domain dependencies."""

import uuid

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.core.database import get_db
from app.core.exceptions import AppError
from app.suppliers.models import Supplier
from app.users.models import User


async def valid_supplier_id(
    supplier_id: uuid.UUID,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Supplier:
    """Resolve a supplier by ID or raise 404 SUPPLIER_NOT_FOUND."""
    supplier = await db.get(Supplier, supplier_id)
    if supplier is None:
        raise AppError(404, "SUPPLIER_NOT_FOUND", "Supplier not found.")
    return supplier

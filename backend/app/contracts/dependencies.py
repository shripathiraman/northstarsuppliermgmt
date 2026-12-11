"""Contract domain FastAPI dependencies (chained validation & request-scoped caching)."""

import uuid

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.contracts.models import Contract
from app.contracts.repository import require_visible_contract
from app.core.database import get_db
from app.users.models import User


async def valid_visible_contract(
    contract_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Contract:
    """Resolve a visible contract by ID or audit visibility denial and raise 404."""
    return await require_visible_contract(
        db,
        current_user,
        contract_id,
        path=request.url.path,
        method=request.method,
    )

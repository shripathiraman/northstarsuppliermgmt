"""Renewal domain FastAPI dependencies."""

import uuid

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.contracts.models import Contract
from app.contracts.repository import require_visible_contract
from app.core.database import get_db
from app.core.exceptions import AppError
from app.renewals import repository
from app.renewals.models import RenewalCase
from app.users.models import User


async def valid_visible_renewal_case(
    renewal_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> tuple[RenewalCase, Contract]:
    """Resolve a renewal case and verify its parent contract is visible to current_user."""
    case = await repository.get_renewal_case_by_id(db, renewal_id)
    if case is None:
        raise AppError(404, "NOT_FOUND", "Renewal case not found")
    contract = await require_visible_contract(
        db,
        current_user,
        case.contract_id,
        path=request.url.path,
        method=request.method,
    )
    return case, contract

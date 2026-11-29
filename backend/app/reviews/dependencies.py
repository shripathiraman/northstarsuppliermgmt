"""FastAPI dependencies for resolving visible ReviewCycles and Steps (CC-06)."""

import uuid

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.contracts.models import Contract
from app.contracts.repository import get_visible_contract
from app.core.audit import record_permission_denied
from app.core.database import get_db
from app.core.exceptions import AppError
from app.reviews import repository
from app.reviews.models import ReviewCycle
from app.users.models import User


async def valid_visible_cycle(
    cycle_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> tuple[ReviewCycle, Contract]:
    """Return (cycle, contract) if visible under BR-7; otherwise audit and raise 404."""
    cycle = await repository.get_cycle_by_id(db, cycle_id)
    if cycle is None:
        raise AppError(404, "REVIEW_CYCLE_NOT_FOUND", "Review cycle not found.")

    contract = await get_visible_contract(db, current_user, cycle.contract_id)
    if contract is None:
        await record_permission_denied(
            db,
            actor=current_user,
            method=request.method,
            path=request.url.path,
            status_code=404,
            error_code="REVIEW_CYCLE_NOT_FOUND",
            reason="Review cycle contract visibility denied",
            entity_type="REVIEW_CYCLE",
            entity_id=cycle_id,
            contract_id=cycle.contract_id,
        )
        raise AppError(404, "REVIEW_CYCLE_NOT_FOUND", "Review cycle not found.")
    return cycle, contract

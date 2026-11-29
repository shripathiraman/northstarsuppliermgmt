"""Repository helpers for RenewalCase and RenewalReview."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.enums import RenewalCaseStatus
from app.renewals.models import RenewalCase


async def get_renewal_case_by_id(
    db: AsyncSession, renewal_id: uuid.UUID
) -> RenewalCase | None:
    stmt = (
        select(RenewalCase)
        .options(selectinload(RenewalCase.reviews))
        .where(RenewalCase.id == renewal_id)
    )
    return await db.scalar(stmt)


async def get_open_case_for_contract(
    db: AsyncSession, contract_id: uuid.UUID
) -> RenewalCase | None:
    stmt = (
        select(RenewalCase)
        .options(selectinload(RenewalCase.reviews))
        .where(
            RenewalCase.contract_id == contract_id,
            RenewalCase.status.in_(
                [RenewalCaseStatus.OPEN.value, RenewalCaseStatus.IN_REVIEW.value]
            ),
        )
    )
    return await db.scalar(stmt)


async def list_cases_for_contract(
    db: AsyncSession, contract_id: uuid.UUID
) -> list[RenewalCase]:
    stmt = (
        select(RenewalCase)
        .options(selectinload(RenewalCase.reviews))
        .where(RenewalCase.contract_id == contract_id)
        .order_by(RenewalCase.started_at.desc())
    )
    return list((await db.scalars(stmt)).all())

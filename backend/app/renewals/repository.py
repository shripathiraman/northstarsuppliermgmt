"""Repository helpers for RenewalCase and RenewalReview."""

import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.contracts.models import ContractVersion
from app.core.enums import RenewalCaseStatus, UserRole
from app.renewals.models import RenewalCase, RenewalReview
from app.users.models import User


async def get_renewal_case_by_id(
    db: AsyncSession, renewal_id: uuid.UUID
) -> RenewalCase | None:
    stmt = (
        select(RenewalCase)
        .options(selectinload(RenewalCase.reviews))
        .where(RenewalCase.id == renewal_id)
        .execution_options(populate_existing=True)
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


async def get_current_contract_version(
    db: AsyncSession, contract_id: uuid.UUID
) -> ContractVersion | None:
    stmt = (
        select(ContractVersion)
        .where(ContractVersion.contract_id == contract_id)
        .order_by(ContractVersion.version_no.desc())
        .limit(1)
    )
    return await db.scalar(stmt)


async def get_active_users_by_ids(
    db: AsyncSession, user_ids: list[uuid.UUID]
) -> dict[uuid.UUID, User]:
    if not user_ids:
        return {}
    rows = (
        await db.scalars(
            select(User).where(User.id.in_(user_ids), User.active.is_(True))
        )
    ).all()
    return {u.id: u for u in rows}


async def get_active_procurement_user_ids(db: AsyncSession) -> list[uuid.UUID]:
    stmt = select(User.id).where(
        User.role == UserRole.PROCUREMENT, User.active.is_(True)
    )
    return list((await db.scalars(stmt)).all())


async def replace_case_reviews(
    db: AsyncSession,
    case_id: uuid.UUID,
    new_reviews: list[RenewalReview],
) -> None:
    await db.execute(delete(RenewalReview).where(RenewalReview.renewal_case_id == case_id))
    db.add_all(new_reviews)
    await db.flush()

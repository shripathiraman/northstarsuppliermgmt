"""Repository helpers for RenewalCase and RenewalReview."""

import uuid
from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.contracts.models import Contract, ContractVersion
from app.contracts.repository import visibility_predicate
from app.core.enums import ContractStatus, RenewalCaseStatus, UserRole
from app.renewals.models import RenewalCase, RenewalReview
from app.suppliers.models import Supplier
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


async def list_due_renewal_contracts(
    db: AsyncSession,
    user: User,
    *,
    today: date,
    days: int,
) -> list[tuple[Contract, str, list[RenewalCase]]]:
    cutoff = today + timedelta(days=days)
    stmt = (
        select(Contract, Supplier.name)
        .join(Supplier, Supplier.id == Contract.supplier_id)
        .where(
            visibility_predicate(user),
            Contract.status.in_(
                [ContractStatus.APPROVED, ContractStatus.SIGNED, ContractStatus.ACTIVE]
            ),
            Contract.expiry_date >= today,
            Contract.notice_deadline <= cutoff,
        )
        .order_by(Contract.notice_deadline.asc())
    )
    rows = (await db.execute(stmt)).all()
    if not rows:
        return []
    contract_ids = [c.id for c, _ in rows]
    cases_stmt = (
        select(RenewalCase)
        .where(RenewalCase.contract_id.in_(contract_ids))
        .order_by(RenewalCase.started_at.desc())
    )
    all_cases = (await db.scalars(cases_stmt)).all()
    cases_by_contract: dict[uuid.UUID, list[RenewalCase]] = {}
    for c in all_cases:
        cases_by_contract.setdefault(c.contract_id, []).append(c)
    return [(contract, sup_name, cases_by_contract.get(contract.id, [])) for contract, sup_name in rows]

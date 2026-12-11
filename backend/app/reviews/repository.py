"""Database queries for the unified ReviewCycle domain (CC-06)."""

import uuid
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.contracts.models import Contract, ContractVersion
from app.contracts.repository import visibility_predicate
from app.core.enums import (
    ContractStatus,
    ReviewCycleStatus,
    UserRole,
)
from app.reviews.models import ReviewCycle, ReviewRoundEvent, ReviewStep
from app.suppliers.models import Supplier
from app.users.models import User

ACTIVE_CYCLE_STATUSES = (
    ReviewCycleStatus.OPEN,
    ReviewCycleStatus.IN_REVIEW,
    ReviewCycleStatus.RETURNED,
)


def _cycle_load_options():
    return (
        selectinload(ReviewCycle.steps).joinedload(ReviewStep.reviewer),
        selectinload(ReviewCycle.steps).joinedload(ReviewStep.delegated_from),
        selectinload(ReviewCycle.round_events).joinedload(ReviewRoundEvent.actor),
        joinedload(ReviewCycle.contract_version),
        joinedload(ReviewCycle.baseline_version),
    )


async def get_cycle_by_id(
    db: AsyncSession,
    cycle_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> ReviewCycle | None:
    stmt = (
        select(ReviewCycle)
        .options(*_cycle_load_options())
        .where(ReviewCycle.id == cycle_id)
        .execution_options(populate_existing=True)
    )
    if for_update:
        stmt = stmt.with_for_update(of=ReviewCycle)
    return await db.scalar(stmt)


async def get_active_cycle_for_contract(
    db: AsyncSession,
    contract_id: uuid.UUID,
) -> ReviewCycle | None:
    stmt = (
        select(ReviewCycle)
        .options(*_cycle_load_options())
        .where(
            ReviewCycle.contract_id == contract_id,
            ReviewCycle.status.in_(ACTIVE_CYCLE_STATUSES),
        )
        .order_by(ReviewCycle.round_no.desc())
        .limit(1)
        .execution_options(populate_existing=True)
    )
    return await db.scalar(stmt)


async def get_latest_cycle_for_contract(
    db: AsyncSession,
    contract_id: uuid.UUID,
) -> ReviewCycle | None:
    stmt = (
        select(ReviewCycle)
        .options(*_cycle_load_options())
        .where(ReviewCycle.contract_id == contract_id)
        .order_by(ReviewCycle.round_no.desc())
        .limit(1)
        .execution_options(populate_existing=True)
    )
    return await db.scalar(stmt)


async def list_cycles_for_contract(
    db: AsyncSession,
    contract_id: uuid.UUID,
) -> list[ReviewCycle]:
    stmt = (
        select(ReviewCycle)
        .options(*_cycle_load_options())
        .where(ReviewCycle.contract_id == contract_id)
        .order_by(ReviewCycle.round_no.desc())
        .execution_options(populate_existing=True)
    )
    return list((await db.scalars(stmt)).all())


async def next_round_no(db: AsyncSession, contract_id: uuid.UUID) -> int:
    max_no = await db.scalar(
        select(func.coalesce(func.max(ReviewCycle.round_no), 0)).where(
            ReviewCycle.contract_id == contract_id
        )
    )
    return int(max_no or 0) + 1


async def get_latest_version(
    db: AsyncSession,
    contract_id: uuid.UUID,
) -> ContractVersion | None:
    return await db.scalar(
        select(ContractVersion)
        .where(ContractVersion.contract_id == contract_id)
        .order_by(ContractVersion.version_no.desc())
        .limit(1)
    )


async def get_latest_approved_version(
    db: AsyncSession,
    contract_id: uuid.UUID,
) -> ContractVersion | None:
    from app.core.enums import VersionStatus

    return await db.scalar(
        select(ContractVersion)
        .where(
            ContractVersion.contract_id == contract_id,
            ContractVersion.version_status == VersionStatus.APPROVED,
        )
        .order_by(ContractVersion.version_no.desc())
        .limit(1)
    )


async def list_contract_versions(
    db: AsyncSession,
    contract_id: uuid.UUID,
) -> list[ContractVersion]:
    return list(
        (
            await db.scalars(
                select(ContractVersion)
                .where(ContractVersion.contract_id == contract_id)
                .order_by(ContractVersion.version_no.desc())
            )
        ).all()
    )


async def get_step_by_id(
    db: AsyncSession,
    cycle_id: uuid.UUID,
    step_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> ReviewStep | None:
    stmt = (
        select(ReviewStep)
        .options(
            joinedload(ReviewStep.reviewer),
            joinedload(ReviewStep.delegated_from),
        )
        .where(ReviewStep.id == step_id, ReviewStep.cycle_id == cycle_id)
    )
    if for_update:
        stmt = stmt.with_for_update(of=ReviewStep)
    return await db.scalar(stmt)


async def get_active_procurement_users(db: AsyncSession) -> list[User]:
    return list(
        (
            await db.scalars(
                select(User)
                .where(User.role == UserRole.PROCUREMENT, User.active.is_(True))
                .order_by(User.email)
            )
        ).all()
    )


async def list_due_contracts_with_cycles(
    db: AsyncSession,
    user: User,
    today: date,
    deadline_cutoff: date,
) -> list[tuple[Contract, str]]:
    stmt = (
        select(Contract, Supplier.name.label("supplier_name"))
        .join(Supplier, Supplier.id == Contract.supplier_id)
        .where(
            visibility_predicate(user),
            Contract.status != ContractStatus.TERMINATED,
            Contract.expiry_date >= today,
            Contract.notice_deadline <= deadline_cutoff,
        )
        .order_by(Contract.notice_deadline.asc(), Contract.contract_ref.asc())
    )
    return [(row[0], row[1]) for row in (await db.execute(stmt)).all()]

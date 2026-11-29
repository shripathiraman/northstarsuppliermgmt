"""Contract repository with shared BR-7 visibility and BR-2..BR-6 bucket queries."""

import uuid
from datetime import date

from sqlalchemy import and_, case, exists, func, literal, not_, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.auth.config import get_auth_settings
from app.contracts.buckets import (
    sql_awaiting_me_expr,
    sql_bucket_expr,
    sql_days_to_notice,
    sql_is_expired,
)
from app.contracts.models import Contract, ContractVersion
from app.core.audit import record_permission_denied
from app.core.database import escape_like
from app.core.enums import ContractStatus, UserRole
from app.core.exceptions import AppError
from app.reviews.models import ReviewCycle, ReviewRoundEvent, ReviewStep
from app.suppliers.models import Supplier
from app.users.models import User


def sql_setup_incomplete_expr():
    """A DRAFT / IN_REVIEW contract with no document or no review steps still needs setting up."""
    has_version = exists().where(ContractVersion.contract_id == Contract.id)
    has_step = exists(
        select(literal(1))
        .select_from(ReviewStep)
        .join(ReviewCycle, ReviewCycle.id == ReviewStep.cycle_id)
        .where(ReviewCycle.contract_id == Contract.id)
    )
    return and_(
        Contract.status.in_([ContractStatus.DRAFT, ContractStatus.IN_REVIEW]),
        not_(and_(has_version, has_step)),
    )


def visibility_predicate(user: User, mode: str | None = None):
    """Single SQL visibility predicate implementing BR-7 (ALL vs SCOPED) and confidential access.

    ADMIN sees all contracts.
    Confidential contracts are otherwise visible only to owner, next-action owner,
    assigned reviewers (on any cycle step), and the creator — in both ALL and SCOPED modes.
    """
    if user.role == UserRole.ADMIN:
        return true()

    assigned_or_creator = or_(
        Contract.owner_user_id == user.id,
        Contract.next_action_owner_id == user.id,
        Contract.created_by_user_id == user.id,
        Contract.id.in_(
            select(ReviewCycle.contract_id)
            .join(ReviewStep, ReviewStep.cycle_id == ReviewCycle.id)
            .where(ReviewStep.reviewer_user_id == user.id)
        ),
    )

    active_mode = mode or get_auth_settings().visibility_mode
    if active_mode == "ALL" or user.role == UserRole.PROCUREMENT:
        return or_(Contract.confidential.is_(False), assigned_or_creator)

    return assigned_or_creator


async def get_workspace_summary(db: AsyncSession, user: User, today: date) -> dict[str, int]:
    """Compute Due soon, Awaiting me, and At risk counts using the shared predicate."""
    vis = visibility_predicate(user)
    bucket_col = sql_bucket_expr(today)
    awaiting_col = sql_awaiting_me_expr(user)

    stmt = select(
        func.count().filter(bucket_col == "DUE_SOON").label("due_soon"),
        func.count().filter(awaiting_col).label("awaiting_me"),
        func.count().filter(bucket_col == "AT_RISK").label("at_risk"),
    ).where(vis)

    row = (await db.execute(stmt)).mappings().one()
    return {
        "due_soon": int(row["due_soon"] or 0),
        "awaiting_me": int(row["awaiting_me"] or 0),
        "at_risk": int(row["at_risk"] or 0),
    }


async def list_visible_contracts(
    db: AsyncSession,
    user: User,
    today: date,
    *,
    q: str | None = None,
    bucket: str | None = None,
    page: int = 1,
    size: int = 25,
) -> tuple[list[dict], int]:
    """Return paged visible contracts sorted by nearest notice deadline (expired last)."""
    vis = visibility_predicate(user)
    bucket_col = sql_bucket_expr(today).label("bucket")
    days_col = sql_days_to_notice(today).label("days_to_notice")
    awaiting_col = sql_awaiting_me_expr(user).label("awaiting_me")
    expired_sort = case((sql_is_expired(today), literal(1)), else_=literal(0))

    filters = [vis]
    if q:
        pattern = f"%{escape_like(q.strip())}%"
        filters.append(
            or_(
                Contract.contract_ref.ilike(pattern, escape="\\"),
                Contract.title.ilike(pattern, escape="\\"),
                Supplier.name.ilike(pattern, escape="\\"),
            )
        )

    if bucket == "DUE_SOON":
        filters.append(sql_bucket_expr(today) == "DUE_SOON")
    elif bucket == "AT_RISK":
        filters.append(sql_bucket_expr(today) == "AT_RISK")
    elif bucket == "AWAITING_ME":
        filters.append(sql_awaiting_me_expr(user))

    total = (
        await db.scalar(
            select(func.count(Contract.id))
            .select_from(Contract)
            .join(Supplier, Contract.supplier_id == Supplier.id)
            .where(*filters)
        )
        or 0
    )

    stmt = (
        select(
            Contract.id,
            Contract.contract_ref,
            Contract.title,
            Supplier.name.label("supplier_name"),
            Contract.notice_deadline,
            days_col,
            bucket_col,
            awaiting_col,
            Contract.status,
            Contract.confidential,
            sql_setup_incomplete_expr().label("setup_incomplete"),
        )
        .select_from(Contract)
        .join(Supplier, Contract.supplier_id == Supplier.id)
        .where(*filters)
        .order_by(expired_sort.asc(), Contract.notice_deadline.asc(), Contract.contract_ref.asc())
        .offset((page - 1) * size)
        .limit(size)
    )

    rows = [dict(r) for r in (await db.execute(stmt)).mappings().all()]
    return rows, int(total)


DUPLICATE_TITLE_SIMILARITY = 0.4


async def find_possible_duplicates(
    db: AsyncSession,
    user: User,
    today: date,
    *,
    supplier_id: uuid.UUID,
    contract_type: str | None = None,
    title: str | None = None,
    limit: int = 10,
) -> list[dict]:
    """Open contracts with the same supplier and the same type or a similar title (Q14, Q34).

    Uses the shared visibility predicate, so a confidential contract the user cannot see is
    never returned (no title, reference or count leaks).
    """
    match_conditions = []
    if contract_type:
        match_conditions.append(Contract.contract_type == contract_type)
    if title and len(title.strip()) >= 3:
        match_conditions.append(
            func.northstar.similarity(Contract.title, title.strip()) > DUPLICATE_TITLE_SIMILARITY
        )
    if not match_conditions:
        return []

    stmt = (
        select(
            Contract.id,
            Contract.contract_ref,
            Contract.title,
            Contract.contract_type,
            Contract.status,
            Contract.expiry_date,
        )
        .where(
            visibility_predicate(user),
            Contract.supplier_id == supplier_id,
            Contract.status != ContractStatus.TERMINATED,
            Contract.expiry_date >= today,
            or_(*match_conditions),
        )
        .order_by(Contract.expiry_date.asc(), Contract.contract_ref.asc())
        .limit(limit)
    )
    return [dict(r) for r in (await db.execute(stmt)).mappings().all()]


async def get_visible_contract(
    db: AsyncSession,
    user: User,
    contract_id: uuid.UUID,
) -> Contract | None:
    """Fetch a contract by ID only if visible to the user under BR-7."""
    stmt = (
        select(Contract)
        .options(
            joinedload(Contract.supplier),
            joinedload(Contract.owner),
            joinedload(Contract.next_action_owner),
            selectinload(Contract.versions).joinedload(ContractVersion.uploader),
            selectinload(Contract.review_cycles)
            .selectinload(ReviewCycle.steps)
            .joinedload(ReviewStep.reviewer),
            selectinload(Contract.review_cycles)
            .selectinload(ReviewCycle.steps)
            .joinedload(ReviewStep.delegated_from),
            selectinload(Contract.review_cycles)
            .selectinload(ReviewCycle.round_events)
            .joinedload(ReviewRoundEvent.actor),
        )
        .where(Contract.id == contract_id, visibility_predicate(user))
        .execution_options(populate_existing=True)
    )
    return await db.scalar(stmt)


async def require_visible_contract(
    db: AsyncSession,
    user: User,
    contract_id: uuid.UUID,
    *,
    path: str,
    method: str = "GET",
) -> Contract:
    """Return a visible contract or audit a BR-7 visibility denial and raise 404."""
    contract = await get_visible_contract(db, user, contract_id)
    if contract is not None:
        return contract

    exists = await db.scalar(select(Contract.id).where(Contract.id == contract_id))
    if exists is not None:
        await record_permission_denied(
            db,
            actor=user,
            method=method,
            path=path,
            status_code=404,
            error_code="CONTRACT_NOT_FOUND",
            reason="Contract visibility denied",
            entity_type="CONTRACT",
            entity_id=contract_id,
            contract_id=contract_id,
        )
    raise AppError(404, "CONTRACT_NOT_FOUND", "Contract not found.")

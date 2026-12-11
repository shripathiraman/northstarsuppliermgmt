"""Contract repository with shared BR-7 visibility and BR-2..BR-6 bucket queries."""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import and_, case, exists, func, literal, not_, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, joinedload, selectinload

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
from app.core.enums import (
    ContractCategory,
    ContractStatus,
    ReviewCyclePurpose,
    ReviewCycleStatus,
    ReviewStepStatus,
    UserRole,
)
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


# --- CC-12 Portfolio overview aggregates (every query filtered by visibility_predicate) ---

_LIVE_STATUSES = (ContractStatus.SIGNED, ContractStatus.ACTIVE)
_OPEN_CYCLE_STATUSES = (ReviewCycleStatus.OPEN, ReviewCycleStatus.IN_REVIEW)


def sql_is_live_contract(today: date):
    """SIGNED or ACTIVE and not expired/terminated (CC-12 D3)."""
    return and_(Contract.status.in_(_LIVE_STATUSES), not_(sql_is_expired(today)))


async def get_dashboard_counts(db: AsyncSession, user: User, today: date) -> dict[str, int]:
    """Count active, notice <= 90 days, live-without-value and open-review contracts (CC-12)."""
    bucket_col = sql_bucket_expr(today)
    open_cycle = exists(
        select(literal(1))
        .select_from(ReviewCycle)
        .where(
            ReviewCycle.contract_id == Contract.id,
            ReviewCycle.status.in_(_OPEN_CYCLE_STATUSES),
        )
    )
    stmt = select(
        func.count()
        .filter(Contract.status == ContractStatus.ACTIVE, not_(sql_is_expired(today)))
        .label("active_contracts"),
        func.count().filter(bucket_col.in_(("DUE_SOON", "AT_RISK"))).label("notice_90_days"),
        # A value without a currency cannot be summed safely -> "without value" (PO, 5 Dec 2026).
        func.count()
        .filter(sql_is_live_contract(today), or_(Contract.value.is_(None), Contract.currency.is_(None)))
        .label("live_without_value"),
        func.count().filter(open_cycle).label("open_review_cycles"),
    ).where(visibility_predicate(user))

    row = (await db.execute(stmt)).mappings().one()
    return {key: int(value or 0) for key, value in row.items()}


async def get_live_value_by_currency(
    db: AsyncSession, user: User, today: date
) -> list[dict[str, object]]:
    """Sum live contract values per currency, largest first (CC-12 D3). No FX conversion."""
    amount = func.sum(Contract.value)
    stmt = (
        select(Contract.currency, amount.label("amount"), func.count().label("contracts"))
        .where(
            visibility_predicate(user),
            sql_is_live_contract(today),
            Contract.value.is_not(None),
            Contract.currency.is_not(None),
        )
        .group_by(Contract.currency)
        .order_by(amount.desc(), Contract.currency.asc())
    )
    rows = (await db.execute(stmt)).mappings().all()
    return [
        {
            "currency": r["currency"],
            "amount": Decimal(r["amount"]).quantize(Decimal("0.01")),
            "contracts": int(r["contracts"]),
        }
        for r in rows
    ]


async def list_needs_action(
    db: AsyncSession, user: User, today: date, limit: int
) -> tuple[list[dict[str, object]], int]:
    """Visible contracts needing action, most urgent reason first (CC-12 D5).

    Order: AT_RISK (fewest days to notice first, so passed notices lead) -> AWAITING_ME ->
    DUE_SOON; ties by days to notice, then contract_ref. Each contract appears once.
    """
    bucket_col = sql_bucket_expr(today)
    awaiting_col = sql_awaiting_me_expr(user)
    days_col = sql_days_to_notice(today)
    reason_col = case(
        (bucket_col == "AT_RISK", literal("AT_RISK")),
        (awaiting_col, literal("AWAITING_ME")),
        (bucket_col == "DUE_SOON", literal("DUE_SOON")),
        else_=None,
    )
    rank_col = case(
        (bucket_col == "AT_RISK", literal(1)),
        (awaiting_col, literal(2)),
        else_=literal(3),
    )
    conditions = (visibility_predicate(user), reason_col.is_not(None))

    total = await db.scalar(select(func.count()).select_from(Contract).where(*conditions))

    owner = aliased(User)
    stmt = (
        select(
            Contract.id.label("contract_id"),
            Contract.contract_ref,
            Contract.title,
            Supplier.name.label("supplier_name"),
            owner.full_name.label("owner_name"),
            Contract.status,
            Contract.notice_deadline,
            days_col.label("days_to_notice"),
            reason_col.label("reason"),
        )
        .join(Supplier, Supplier.id == Contract.supplier_id)
        .join(owner, owner.id == Contract.owner_user_id)
        .where(*conditions)
        .order_by(rank_col, days_col.asc(), Contract.contract_ref.asc())
        .limit(limit)
    )
    rows = (await db.execute(stmt)).mappings().all()
    return [dict(r) for r in rows], int(total or 0)


_ALLOWED_SORT_COLUMNS = {
    "notice_deadline": Contract.notice_deadline,
    "expiry_date": Contract.expiry_date,
    "value": Contract.value,
    "title": Contract.title,
    "updated_at": Contract.updated_at,
}


def _resolve_contract_sort(today: date, sort: str, order: str) -> list:
    if sort not in _ALLOWED_SORT_COLUMNS:
        raise AppError(
            422,
            "INVALID_SORT_FIELD",
            f"Unsupported sort field '{sort}'. Allowed: {', '.join(_ALLOWED_SORT_COLUMNS)}.",
        )
    if order not in ("asc", "desc"):
        raise AppError(422, "INVALID_SORT_ORDER", "Sort order must be 'asc' or 'desc'.")

    col = _ALLOWED_SORT_COLUMNS[sort]
    if sort == "notice_deadline" and order == "asc":
        expired_sort = case((sql_is_expired(today), literal(1)), else_=literal(0))
        return [expired_sort.asc(), col.asc(), Contract.contract_ref.asc()]

    directed = col.asc().nullslast() if order == "asc" else col.desc().nullslast()
    return [directed, Contract.contract_ref.asc()]


def _build_contract_filters(
    user: User,
    today: date,
    *,
    q: str | None = None,
    bucket: str | None = None,
    status: list[ContractStatus] | None = None,
    category: list[ContractCategory] | None = None,
    supplier_id: uuid.UUID | None = None,
    owner_id: uuid.UUID | None = None,
    mine: bool = False,
    value_min: Decimal | None = None,
    value_max: Decimal | None = None,
) -> list:
    filters = [visibility_predicate(user)]
    if q and q.strip():
        pattern = f"%{escape_like(q.strip())}%"
        filters.append(
            or_(
                Contract.contract_ref.ilike(pattern, escape="\\"),
                Contract.title.ilike(pattern, escape="\\"),
                Supplier.name.ilike(pattern, escape="\\"),
                Supplier.supplier_code.ilike(pattern, escape="\\"),
                Supplier.erp_reference.ilike(pattern, escape="\\"),
            )
        )

    bucket_filters = {
        "DUE_SOON": sql_bucket_expr(today) == "DUE_SOON",
        "AT_RISK": sql_bucket_expr(today) == "AT_RISK",
        "AWAITING_ME": sql_awaiting_me_expr(user),
    }
    if bucket in bucket_filters:
        filters.append(bucket_filters[bucket])

    optional_predicates = [
        (status, lambda v: Contract.status.in_(v)),
        (category, lambda v: Contract.category.in_(v)),
        (supplier_id is not None, lambda _: Contract.supplier_id == supplier_id),
        (owner_id is not None, lambda _: Contract.owner_user_id == owner_id),
        (mine, lambda _: Contract.owner_user_id == user.id),
        (value_min is not None, lambda _: Contract.value >= value_min),
        (value_max is not None, lambda _: Contract.value <= value_max),
    ]
    for cond, pred in optional_predicates:
        if cond:
            filters.append(pred(cond))

    return filters


async def list_visible_contracts(
    db: AsyncSession,
    user: User,
    today: date,
    *,
    q: str | None = None,
    bucket: str | None = None,
    status: list[ContractStatus] | None = None,
    category: list[ContractCategory] | None = None,
    supplier_id: uuid.UUID | None = None,
    owner_id: uuid.UUID | None = None,
    mine: bool = False,
    value_min: Decimal | None = None,
    value_max: Decimal | None = None,
    sort: str = "notice_deadline",
    order: str = "asc",
    page: int = 1,
    size: int = 25,
) -> tuple[list[dict], int]:
    """Return paged visible contracts with filters and sorting."""
    order_by = _resolve_contract_sort(today, sort, order)
    filters = _build_contract_filters(
        user,
        today,
        q=q,
        bucket=bucket,
        status=status,
        category=category,
        supplier_id=supplier_id,
        owner_id=owner_id,
        mine=mine,
        value_min=value_min,
        value_max=value_max,
    )
    bucket_col = sql_bucket_expr(today).label("bucket")
    days_col = sql_days_to_notice(today).label("days_to_notice")
    awaiting_col = sql_awaiting_me_expr(user).label("awaiting_me")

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
        .order_by(*order_by)
        .offset((page - 1) * size)
        .limit(size)
    )

    rows = [dict(r) for r in (await db.execute(stmt)).mappings().all()]
    return rows, int(total)


async def export_visible_contracts(
    db: AsyncSession,
    user: User,
    today: date,
    *,
    q: str | None = None,
    bucket: str | None = None,
    status: list[ContractStatus] | None = None,
    category: list[ContractCategory] | None = None,
    supplier_id: uuid.UUID | None = None,
    owner_id: uuid.UUID | None = None,
    mine: bool = False,
    value_min: Decimal | None = None,
    value_max: Decimal | None = None,
    sort: str = "notice_deadline",
    order: str = "asc",
    limit: int = 5000,
) -> list[dict]:
    """Return up to 5,000 visible contracts for CSV export using the same filters/sort."""
    order_by = _resolve_contract_sort(today, sort, order)
    filters = _build_contract_filters(
        user,
        today,
        q=q,
        bucket=bucket,
        status=status,
        category=category,
        supplier_id=supplier_id,
        owner_id=owner_id,
        mine=mine,
        value_min=value_min,
        value_max=value_max,
    )
    stmt = (
        select(
            Contract.contract_ref,
            Contract.title,
            Supplier.supplier_code,
            Supplier.name.label("supplier_name"),
            Contract.category,
            Contract.contract_type,
            Contract.status,
            User.full_name.label("owner_name"),
            Contract.start_date,
            Contract.expiry_date,
            Contract.notice_deadline,
            sql_days_to_notice(today).label("days_to_notice"),
            Contract.value,
            Contract.currency,
            Contract.auto_renewal,
            Contract.next_action_text,
        )
        .select_from(Contract)
        .join(Supplier, Contract.supplier_id == Supplier.id)
        .join(User, Contract.owner_user_id == User.id)
        .where(*filters)
        .order_by(*order_by)
        .limit(limit)
    )
    return [dict(r) for r in (await db.execute(stmt)).mappings().all()]


async def list_contract_amendments(
    db: AsyncSession,
    contract_id: uuid.UUID,
) -> list[dict]:
    """Build read-only amendment register from approved AMENDMENT review cycles."""
    cycles = list(
        (
            await db.scalars(
                select(ReviewCycle)
                .options(
                    selectinload(ReviewCycle.contract_version),
                    selectinload(ReviewCycle.creator),
                    selectinload(ReviewCycle.steps).selectinload(ReviewStep.reviewer),
                )
                .where(
                    ReviewCycle.contract_id == contract_id,
                    ReviewCycle.purpose == ReviewCyclePurpose.AMENDMENT,
                    ReviewCycle.status == ReviewCycleStatus.APPROVED,
                )
                .order_by(ReviewCycle.closed_at.desc().nullslast(), ReviewCycle.round_no.desc())
            )
        ).all()
    )
    field_map = (
        ("proposed_value", "value"),
        ("proposed_currency", "currency"),
        ("proposed_start_date", "start_date"),
        ("proposed_expiry_date", "expiry_date"),
        ("proposed_notice_period_days", "notice_period_days"),
        ("proposed_uplift", "uplift"),
        ("proposed_auto_renewal", "auto_renewal"),
    )
    items: list[dict] = []
    for cycle in cycles:
        changed_fields = []
        for src, dst in field_map:
            val = getattr(cycle, src)
            if val is not None:
                changed_fields.append({"field": dst, "from": None, "to": str(val)})
        approvers = [
            {
                "user": step.reviewer,
                "role": step.role.value,
                "decided_at": step.decided_at,
            }
            for step in sorted(cycle.steps, key=lambda s: s.sequence)
            if step.status != ReviewStepStatus.SKIPPED and step.reviewer is not None
        ]
        items.append(
            {
                "cycle_id": cycle.id,
                "approved_at": cycle.closed_at,
                "version_no": cycle.contract_version.version_no if cycle.contract_version else None,
                "change_summary": cycle.change_summary,
                "changed_fields": changed_fields,
                "requested_by": cycle.creator,
                "approvers": approvers,
            }
        )
    return items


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

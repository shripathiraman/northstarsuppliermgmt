"""Contract repository with shared BR-7 visibility and BR-2..BR-6 bucket queries."""

import uuid
from datetime import date

from sqlalchemy import case, func, literal, or_, select, true
from sqlalchemy.orm import Session, joinedload, selectinload

from app.config import get_settings
from app.errors import AppError
from app.models.contract import Contract
from app.models.contract_approval import ContractApproval
from app.models.contract_version import ContractVersion
from app.models.enums import UserRole
from app.models.supplier import Supplier
from app.models.user import User
from app.services.audit_service import record_permission_denied
from app.services.bucket_service import (
    sql_awaiting_me_expr,
    sql_bucket_expr,
    sql_days_to_notice,
    sql_is_expired,
)


def escape_like(term: str) -> str:
    """Escape SQL LIKE wildcards so user search terms are treated literally."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def visibility_predicate(user: User, mode: str | None = None):
    """Single SQL visibility predicate implementing BR-7 (ALL vs SCOPED)."""
    active_mode = mode or get_settings().visibility_mode
    if active_mode == "ALL" or user.role in (UserRole.PROCUREMENT, UserRole.ADMIN):
        return true()

    return or_(
        Contract.owner_user_id == user.id,
        Contract.next_action_owner_id == user.id,
        Contract.id.in_(
            select(ContractApproval.contract_id).where(
                ContractApproval.approver_user_id == user.id
            )
        ),
    )


def get_workspace_summary(db: Session, user: User, today: date) -> dict[str, int]:
    """Compute Due soon, Awaiting me, and At risk counts using the shared predicate."""
    vis = visibility_predicate(user)
    bucket_col = sql_bucket_expr(today)
    awaiting_col = sql_awaiting_me_expr(user)

    stmt = select(
        func.count().filter(bucket_col == "DUE_SOON").label("due_soon"),
        func.count().filter(awaiting_col).label("awaiting_me"),
        func.count().filter(bucket_col == "AT_RISK").label("at_risk"),
    ).where(vis)

    row = db.execute(stmt).mappings().one()
    return {
        "due_soon": int(row["due_soon"] or 0),
        "awaiting_me": int(row["awaiting_me"] or 0),
        "at_risk": int(row["at_risk"] or 0),
    }


def list_visible_contracts(
    db: Session,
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
        db.scalar(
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
        )
        .select_from(Contract)
        .join(Supplier, Contract.supplier_id == Supplier.id)
        .where(*filters)
        .order_by(expired_sort.asc(), Contract.notice_deadline.asc(), Contract.contract_ref.asc())
        .offset((page - 1) * size)
        .limit(size)
    )

    rows = [dict(r) for r in db.execute(stmt).mappings().all()]
    return rows, int(total)


def get_visible_contract(
    db: Session,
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
            selectinload(Contract.approvals).joinedload(ContractApproval.approver),
        )
        .where(Contract.id == contract_id, visibility_predicate(user))
    )
    return db.scalar(stmt)


def require_visible_contract(
    db: Session,
    user: User,
    contract_id: uuid.UUID,
    *,
    path: str,
) -> Contract:
    """Return a visible contract or audit a BR-7 visibility denial and raise 404."""
    contract = get_visible_contract(db, user, contract_id)
    if contract is not None:
        return contract

    exists = db.scalar(select(Contract.id).where(Contract.id == contract_id))
    if exists is not None:
        record_permission_denied(
            db,
            actor=user,
            method="GET",
            path=path,
            status_code=404,
            error_code="CONTRACT_NOT_FOUND",
            reason="Contract visibility denied",
            entity_type="CONTRACT",
            entity_id=contract_id,
            contract_id=contract_id,
        )
    raise AppError(404, "CONTRACT_NOT_FOUND", "Contract not found.")

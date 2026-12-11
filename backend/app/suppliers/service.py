"""Supplier management business logic."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import exists, func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.contracts.buckets import business_today
from app.contracts.models import Contract
from app.contracts.repository import (
    list_visible_contracts,
    sql_is_live_contract,
    visibility_predicate,
)
from app.contracts.schemas import ActivityEventOut, ContractListItemOut, UserSummary
from app.core.audit import AuditEvent, format_activity_label, record_audit_event
from app.core.concurrency import check_expected_version
from app.core.database import escape_like
from app.core.enums import (
    COMPLIANCE_DOC_TYPES,
    AuditAction,
    ContractStatus,
    DocumentOwnerType,
    DocumentStatus,
    ReviewCycleStatus,
    SupplierRisk,
    SupplierStatus,
)
from app.core.exceptions import AppError
from app.documents.models import Document
from app.reviews.models import ReviewCycle
from app.suppliers.erp import get_erp_adapter, validate_against_erp
from app.suppliers.models import Supplier
from app.suppliers.schemas import (
    ComplianceDocumentOut,
    CurrencyTotalOut,
    SupplierComplianceOut,
    SupplierCreate,
    SupplierOut,
    SupplierOverviewOut,
    SupplierOverviewTotalsOut,
    SupplierStatusChange,
    SupplierUpdate,
)
from app.users.models import User

_ALLOWED_TRANSITIONS: dict[SupplierStatus, set[SupplierStatus]] = {
    SupplierStatus.ONBOARDING: {SupplierStatus.ACTIVE},
    SupplierStatus.ACTIVE: {SupplierStatus.BLOCKED, SupplierStatus.INACTIVE},
    SupplierStatus.BLOCKED: {SupplierStatus.ACTIVE},
    SupplierStatus.INACTIVE: {SupplierStatus.ACTIVE},
}

_LIVE_CONTRACT_STATUSES = (
    ContractStatus.IN_REVIEW,
    ContractStatus.APPROVED,
    ContractStatus.SIGNED,
    ContractStatus.ACTIVE,
)


async def _next_supplier_code(db: AsyncSession) -> str:
    seq_val = (await db.execute(text("SELECT nextval('northstar.supplier_code_seq')"))).scalar_one()
    return f"SUP-{int(seq_val):04d}"


async def _check_supplier_uniqueness(
    db: AsyncSession,
    *,
    name: str,
    country: str,
    erp_reference: str | None,
    exclude_id: uuid.UUID | None = None,
) -> None:
    dup_stmt = select(Supplier.id).where(
        func.lower(Supplier.name) == name.lower(),
        Supplier.country == country,
    )
    if exclude_id is not None:
        dup_stmt = dup_stmt.where(Supplier.id != exclude_id)
    if await db.scalar(dup_stmt) is not None:
        raise AppError(
            409,
            "SUPPLIER_DUPLICATE",
            f"A supplier with this name already exists in {country}.",
        )

    if erp_reference:
        erp_stmt = select(Supplier.id).where(Supplier.erp_reference == erp_reference)
        if exclude_id is not None:
            erp_stmt = erp_stmt.where(Supplier.id != exclude_id)
        if await db.scalar(erp_stmt) is not None:
            raise AppError(
                409,
                "ERP_REFERENCE_DUPLICATE",
                "This ERP reference is already assigned to another supplier.",
            )


def _clean_optional(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _raise_supplier_integrity_error(exc: IntegrityError, country: str) -> None:
    msg = str(exc.orig)
    if "erp_reference" in msg:
        raise AppError(
            409,
            "ERP_REFERENCE_DUPLICATE",
            "This ERP reference is already assigned to another supplier.",
        ) from exc
    raise AppError(
        409,
        "SUPPLIER_DUPLICATE",
        f"A supplier with this name already exists in {country}.",
    ) from exc


async def create_supplier(
    db: AsyncSession,
    payload: SupplierCreate,
    actor: User,
    *,
    commit: bool = True,
) -> Supplier:
    """Create a new supplier and record SUPPLIER_CREATED."""
    clean_name = payload.name.strip()
    clean_country = payload.country.strip().upper()
    clean_erp = _clean_optional(payload.erp_reference)

    await _check_supplier_uniqueness(
        db,
        name=clean_name,
        country=clean_country,
        erp_reference=clean_erp,
    )
    if clean_erp:
        validate_against_erp(
            get_erp_adapter(), erp_reference=clean_erp, name=clean_name, country=clean_country
        )
    initial_status = SupplierStatus.ACTIVE if clean_erp else SupplierStatus.ONBOARDING
    supplier = Supplier(
        supplier_code=await _next_supplier_code(db),
        name=clean_name,
        country=clean_country,
        category=payload.category.strip(),
        erp_reference=clean_erp,
        contact_name=_clean_optional(payload.contact_name),
        contact_email=str(payload.contact_email) if payload.contact_email else None,
        status=initial_status,
    )
    db.add(supplier)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        _raise_supplier_integrity_error(exc, clean_country)

    record_audit_event(
        db,
        entity_type="SUPPLIER",
        entity_id=supplier.id,
        action=AuditAction.SUPPLIER_CREATED,
        actor_user_id=actor.id,
        details={
            "supplier_code": supplier.supplier_code,
            "name": supplier.name,
            "status": supplier.status.value,
        },
    )
    await db.flush()
    if commit:
        try:
            await db.commit()
        except IntegrityError as exc:
            await db.rollback()
            _raise_supplier_integrity_error(exc, clean_country)
        await db.refresh(supplier)
    return supplier


async def list_suppliers(
    db: AsyncSession,
    actor: User,
    *,
    q: str | None = None,
    status: SupplierStatus | None = None,
    risk: SupplierRisk | None = None,
    page: int = 1,
    size: int = 25,
) -> tuple[list[SupplierOut], int]:
    """List suppliers with optional search, status, risk filter, and visibility-safe contract counts."""
    filters = []
    if q and q.strip():
        pattern = f"%{escape_like(q.strip())}%"
        filters.append(
            or_(
                Supplier.name.ilike(pattern, escape="\\"),
                Supplier.supplier_code.ilike(pattern, escape="\\"),
                Supplier.erp_reference.ilike(pattern, escape="\\"),
            )
        )
    if status is not None:
        filters.append(Supplier.status == status)
    if risk is not None:
        filters.append(Supplier.risk_rating == risk)

    today = business_today()
    total = await db.scalar(select(func.count(Supplier.id)).where(*filters)) or 0
    vis_count_subq = (
        select(func.count(Contract.id))
        .where(Contract.supplier_id == Supplier.id, visibility_predicate(actor))
        .correlate(Supplier)
        .scalar_subquery()
    )
    comp_expired_subq = exists(
        select(Document.id)
        .where(
            Document.supplier_id == Supplier.id,
            Document.owner_type == DocumentOwnerType.SUPPLIER,
            Document.status == DocumentStatus.ACTIVE,
            Document.doc_type.in_(COMPLIANCE_DOC_TYPES),
            Document.expiry_date.is_not(None),
            Document.expiry_date <= today,
        )
        .correlate(Supplier)
    )
    rows = (
        await db.execute(
            select(
                Supplier,
                vis_count_subq.label("visible_contract_count"),
                comp_expired_subq.label("compliance_expired"),
            )
            .where(*filters)
            .order_by(Supplier.supplier_code.asc())
            .offset((page - 1) * size)
            .limit(size)
        )
    ).all()
    items = []
    for sup, vis_count, comp_expired in rows:
        out = SupplierOut.model_validate(sup)
        out.visible_contract_count = int(vis_count or 0)
        out.compliance_expired = bool(comp_expired)
        items.append(out)
    return items, int(total)


async def get_supplier_overview(
    db: AsyncSession,
    supplier: Supplier,
    actor: User,
) -> SupplierOverviewOut:
    """Return Supplier 360 overview with visibility-safe contract list and aggregates."""
    today = business_today()
    vis = visibility_predicate(actor)

    contract_rows, total_contracts = await list_visible_contracts(
        db,
        actor,
        today,
        supplier_id=supplier.id,
        page=1,
        size=200,
    )
    contracts = [ContractListItemOut.model_validate(r) for r in contract_rows]

    currency_rows = (
        await db.execute(
            select(
                Contract.currency,
                func.coalesce(func.sum(Contract.value), 0).label("total"),
            )
            .where(
                Contract.supplier_id == supplier.id,
                vis,
                Contract.value.is_not(None),
                sql_is_live_contract(today),
            )
            .group_by(Contract.currency)
            .order_by(Contract.currency.asc())
        )
    ).all()
    value_by_currency = [
        CurrencyTotalOut(currency=row.currency, total=row.total) for row in currency_rows
    ]

    next_notice_deadline = await db.scalar(
        select(func.min(Contract.notice_deadline)).where(
            Contract.supplier_id == supplier.id,
            vis,
            Contract.status != ContractStatus.TERMINATED,
            Contract.notice_deadline >= today,
        )
    )

    renewals_due_90d = (
        await db.scalar(
            select(func.count(Contract.id)).where(
                Contract.supplier_id == supplier.id,
                vis,
                Contract.status != ContractStatus.TERMINATED,
                Contract.notice_deadline >= today,
                Contract.notice_deadline <= today + timedelta(days=90),
            )
        )
        or 0
    )

    open_review_cycles = (
        await db.scalar(
            select(func.count(ReviewCycle.id))
            .select_from(ReviewCycle)
            .join(Contract, Contract.id == ReviewCycle.contract_id)
            .where(
                Contract.supplier_id == supplier.id,
                vis,
                ReviewCycle.status.in_(
                    (
                        ReviewCycleStatus.OPEN,
                        ReviewCycleStatus.IN_REVIEW,
                        ReviewCycleStatus.RETURNED,
                    )
                ),
            )
        )
        or 0
    )

    comp_docs = (
        await db.scalars(
            select(Document)
            .where(
                Document.supplier_id == supplier.id,
                Document.owner_type == DocumentOwnerType.SUPPLIER,
                Document.status == DocumentStatus.ACTIVE,
                Document.doc_type.in_(COMPLIANCE_DOC_TYPES),
                Document.expiry_date.is_not(None),
                Document.expiry_date <= today + timedelta(days=60),
            )
            .order_by(Document.expiry_date.asc())
        )
    ).all()
    expired_docs: list[ComplianceDocumentOut] = []
    expiring_60d_docs: list[ComplianceDocumentOut] = []
    for doc in comp_docs:
        if doc.expiry_date is None:
            continue
        days_rem = (doc.expiry_date - today).days
        item = ComplianceDocumentOut(
            id=doc.id,
            title=doc.title,
            doc_type=doc.doc_type,
            expiry_date=doc.expiry_date,
            days_remaining=days_rem,
        )
        if days_rem <= 0:
            expired_docs.append(item)
        else:
            expiring_60d_docs.append(item)

    has_expired_compliance = len(expired_docs) > 0
    sup_out = SupplierOut.model_validate(supplier)
    sup_out.visible_contract_count = int(total_contracts)
    sup_out.compliance_expired = has_expired_compliance

    return SupplierOverviewOut(
        supplier=sup_out,
        contracts=contracts,
        totals=SupplierOverviewTotalsOut(
            visible_contract_count=int(total_contracts),
            value_by_currency=value_by_currency,
            next_notice_deadline=next_notice_deadline,
            renewals_due_90d=int(renewals_due_90d),
            open_review_cycles=int(open_review_cycles),
        ),
        compliance_expired=has_expired_compliance,
        compliance=SupplierComplianceOut(
            expired=expired_docs,
            expiring_60d=expiring_60d_docs,
        ),
    )


async def list_supplier_activity(
    db: AsyncSession,
    supplier_id: uuid.UUID,
    *,
    page: int = 1,
    size: int = 25,
) -> tuple[list[ActivityEventOut], int]:
    """Return newest-first audit events for a supplier."""
    filters = [
        AuditEvent.entity_type == "SUPPLIER",
        AuditEvent.entity_id == supplier_id,
    ]
    total = await db.scalar(select(func.count(AuditEvent.id)).where(*filters)) or 0
    events = list(
        (
            await db.scalars(
                select(AuditEvent)
                .options(selectinload(AuditEvent.actor))
                .where(*filters)
                .order_by(AuditEvent.occurred_at.desc())
                .offset((page - 1) * size)
                .limit(size)
            )
        ).all()
    )
    items = [
        ActivityEventOut(
            id=ev.id,
            action=ev.action.value,
            label=format_activity_label(ev),
            actor=UserSummary.model_validate(ev.actor),
            occurred_at=ev.occurred_at,
        )
        for ev in events
    ]
    return items, int(total)


async def get_supplier(db: AsyncSession, supplier_id: uuid.UUID) -> Supplier:
    """Return a supplier by ID or raise 404 SUPPLIER_NOT_FOUND."""
    supplier = await db.get(Supplier, supplier_id)
    if supplier is None:
        raise AppError(404, "SUPPLIER_NOT_FOUND", "Supplier not found.")
    return supplier


def _normalize_supplier_field(field: str, val: object) -> object:
    if field in {"name", "category"} and isinstance(val, str):
        return val.strip()
    if field in {"erp_reference", "contact_name", "risk_note"}:
        return _clean_optional(val if isinstance(val, str) or val is None else str(val))
    if field == "country" and isinstance(val, str):
        return val.strip().upper()
    if field == "contact_email" and val is not None:
        return str(val)
    return val


async def _ensure_no_live_contracts_for_deactivation(
    db: AsyncSession, supplier_id: uuid.UUID, actor: User
) -> None:
    """S7: Refuse deactivation when supplier has live contracts; list only visible refs."""
    has_live = await db.scalar(
        select(Contract.id)
        .where(
            Contract.supplier_id == supplier_id,
            Contract.status.in_(_LIVE_CONTRACT_STATUSES),
        )
        .limit(1)
    )
    if has_live is None:
        return
    visible_refs = list(
        (
            await db.scalars(
                select(Contract.contract_ref)
                .where(
                    Contract.supplier_id == supplier_id,
                    Contract.status.in_(_LIVE_CONTRACT_STATUSES),
                    visibility_predicate(actor),
                )
                .order_by(Contract.contract_ref.asc())
            )
        ).all()
    )
    raise AppError(
        409,
        "SUPPLIER_HAS_LIVE_CONTRACTS",
        "Cannot deactivate a supplier with live contracts. Block the supplier instead.",
        details={"live_contract_refs": visible_refs},
    )


async def change_supplier_status(
    db: AsyncSession,
    supplier_id: uuid.UUID,
    payload: SupplierStatusChange,
    actor: User,
    *,
    expected_version: int | None = None,
    commit: bool = True,
) -> Supplier:
    """Transition supplier lifecycle status with reason & live-contract guards."""
    supplier = await db.scalar(
        select(Supplier).where(Supplier.id == supplier_id).with_for_update()
    )
    if supplier is None:
        raise AppError(404, "SUPPLIER_NOT_FOUND", "Supplier not found.")

    check_expected_version(
        supplier.version,
        expected_version,
        entity_label="Supplier",
        error_code="STALE_SUPPLIER_VERSION",
    )

    from_status = supplier.status
    to_status = payload.status
    if to_status not in _ALLOWED_TRANSITIONS.get(from_status, set()):
        raise AppError(
            422,
            "INVALID_SUPPLIER_TRANSITION",
            f"Cannot transition supplier from {from_status.value} to {to_status.value}.",
        )

    clean_reason = _clean_optional(payload.reason)
    reason_required = (
        to_status in (SupplierStatus.BLOCKED, SupplierStatus.INACTIVE)
        or from_status == SupplierStatus.BLOCKED
    )
    if reason_required and (clean_reason is None or len(clean_reason) < 10):
        raise AppError(
            422,
            "SUPPLIER_REASON_REQUIRED",
            "A reason of at least 10 characters is required for this status change.",
        )

    if to_status == SupplierStatus.INACTIVE:
        await _ensure_no_live_contracts_for_deactivation(db, supplier.id, actor)

    supplier.status = to_status
    supplier.status_reason = clean_reason
    supplier.status_changed_at = datetime.now(UTC)
    supplier.status_changed_by = actor.id
    supplier.version += 1

    record_audit_event(
        db,
        entity_type="SUPPLIER",
        entity_id=supplier.id,
        action=AuditAction.SUPPLIER_STATUS_CHANGED,
        actor_user_id=actor.id,
        details={
            "from_status": from_status.value,
            "to_status": to_status.value,
            "reason": clean_reason,
        },
    )
    await db.flush()
    if commit:
        await db.commit()
    await db.refresh(supplier)
    return supplier


def _apply_supplier_updates(supplier: Supplier, updates: dict[str, object]) -> list[str]:
    changed_fields: list[str] = []
    for field, raw_val in updates.items():
        val = _normalize_supplier_field(field, raw_val)
        if getattr(supplier, field) != val:
            setattr(supplier, field, val)
            changed_fields.append(field)
    return changed_fields


async def _apply_patch_status_transition(
    db: AsyncSession,
    supplier: Supplier,
    patch_status: SupplierStatus | None,
    actor: User,
) -> bool:
    """Handle back-compat ACTIVE <-> INACTIVE status transitions in PATCH /suppliers/{id}."""
    if patch_status is None or patch_status == supplier.status:
        return False
    if {supplier.status, patch_status} != {SupplierStatus.ACTIVE, SupplierStatus.INACTIVE}:
        raise AppError(
            422,
            "USE_STATUS_ENDPOINT",
            "Use POST /suppliers/{id}/status for this status transition.",
        )
    if patch_status == SupplierStatus.INACTIVE:
        await _ensure_no_live_contracts_for_deactivation(db, supplier.id, actor)
    supplier.status = patch_status
    supplier.status_changed_at = datetime.now(UTC)
    supplier.status_changed_by = actor.id
    return True


def _record_supplier_patch_audits(
    db: AsyncSession,
    supplier: Supplier,
    actor: User,
    *,
    prev_status: SupplierStatus,
    status_changed: bool,
    prev_risk: object,
    changed_fields: list[str],
) -> None:
    if status_changed:
        record_audit_event(
            db,
            entity_type="SUPPLIER",
            entity_id=supplier.id,
            action=AuditAction.SUPPLIER_STATUS_CHANGED,
            actor_user_id=actor.id,
            details={
                "from_status": prev_status.value,
                "to_status": supplier.status.value,
                "reason": None,
            },
        )
    risk_changed = any(f in changed_fields for f in ("risk_rating", "risk_note"))
    if risk_changed:
        record_audit_event(
            db,
            entity_type="SUPPLIER",
            entity_id=supplier.id,
            action=AuditAction.SUPPLIER_RISK_UPDATED,
            actor_user_id=actor.id,
            details={
                "from_risk": prev_risk.value if prev_risk else None,
                "to_risk": supplier.risk_rating.value if supplier.risk_rating else None,
                "risk_note": supplier.risk_note,
            },
        )
    non_risk_fields = [f for f in changed_fields if f not in ("risk_rating", "risk_note")]
    if non_risk_fields:
        record_audit_event(
            db,
            entity_type="SUPPLIER",
            entity_id=supplier.id,
            action=AuditAction.SUPPLIER_UPDATED,
            actor_user_id=actor.id,
            details={"changed_fields": non_risk_fields, "status": supplier.status.value},
        )


async def update_supplier(
    db: AsyncSession,
    supplier_id: uuid.UUID,
    payload: SupplierUpdate,
    actor: User,
    *,
    expected_version: int | None = None,
    commit: bool = True,
) -> Supplier:
    """Partially update or deactivate a supplier."""
    supplier = await db.scalar(
        select(Supplier).where(Supplier.id == supplier_id).with_for_update()
    )
    if supplier is None:
        raise AppError(404, "SUPPLIER_NOT_FOUND", "Supplier not found.")

    check_expected_version(
        supplier.version,
        expected_version,
        entity_label="Supplier",
        error_code="STALE_SUPPLIER_VERSION",
    )

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return supplier

    patch_status = updates.pop("status", None)
    prev_status = supplier.status
    status_changed = await _apply_patch_status_transition(db, supplier, patch_status, actor)

    new_name = (updates.get("name") or supplier.name).strip()
    new_country = (updates.get("country") or supplier.country).strip().upper()
    new_erp = (
        _clean_optional(updates["erp_reference"])
        if "erp_reference" in updates
        else supplier.erp_reference
    )
    await _check_supplier_uniqueness(
        db,
        name=new_name,
        country=new_country,
        erp_reference=new_erp,
        exclude_id=supplier.id,
    )
    identity_changed = any(k in updates for k in ("name", "country", "erp_reference"))
    if new_erp and identity_changed:
        validate_against_erp(
            get_erp_adapter(), erp_reference=new_erp, name=new_name, country=new_country
        )

    prev_risk = supplier.risk_rating
    changed_fields = _apply_supplier_updates(supplier, updates)

    if status_changed or changed_fields:
        supplier.version += 1
        _record_supplier_patch_audits(
            db,
            supplier,
            actor,
            prev_status=prev_status,
            status_changed=status_changed,
            prev_risk=prev_risk,
            changed_fields=changed_fields,
        )
    try:
        await db.flush()
        if commit:
            await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        _raise_supplier_integrity_error(exc, new_country)

    await db.refresh(supplier)
    return supplier

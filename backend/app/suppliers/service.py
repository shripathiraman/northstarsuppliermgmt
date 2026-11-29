"""Supplier management business logic."""

import uuid

from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.concurrency import check_expected_version
from app.core.database import escape_like
from app.core.enums import AuditAction, SupplierStatus
from app.core.exceptions import AppError
from app.suppliers.erp import get_erp_adapter, validate_against_erp
from app.suppliers.models import Supplier
from app.suppliers.schemas import SupplierCreate, SupplierUpdate
from app.users.models import User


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
    supplier = Supplier(
        supplier_code=await _next_supplier_code(db),
        name=clean_name,
        country=clean_country,
        category=payload.category.strip(),
        erp_reference=clean_erp,
        contact_name=_clean_optional(payload.contact_name),
        contact_email=str(payload.contact_email) if payload.contact_email else None,
        status=SupplierStatus.ACTIVE,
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
        details={"supplier_code": supplier.supplier_code, "name": supplier.name},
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
    *,
    q: str | None = None,
    status: SupplierStatus | None = None,
    page: int = 1,
    size: int = 25,
) -> tuple[list[Supplier], int]:
    """List suppliers with optional search and status filter."""
    filters = []
    if q and q.strip():
        pattern = f"%{escape_like(q.strip())}%"
        filters.append(
            or_(
                Supplier.name.ilike(pattern, escape="\\"),
                Supplier.supplier_code.ilike(pattern, escape="\\"),
            )
        )
    if status is not None:
        filters.append(Supplier.status == status)

    total = await db.scalar(select(func.count(Supplier.id)).where(*filters)) or 0
    items = list(
        (
            await db.scalars(
                select(Supplier)
                .where(*filters)
                .order_by(Supplier.supplier_code.asc())
                .offset((page - 1) * size)
                .limit(size)
            )
        ).all()
    )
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
    if field in {"erp_reference", "contact_name"}:
        return _clean_optional(val if isinstance(val, str) or val is None else str(val))
    if field == "country" and isinstance(val, str):
        return val.strip().upper()
    if field == "contact_email" and val is not None:
        return str(val)
    return val


def _apply_supplier_updates(supplier: Supplier, updates: dict[str, object]) -> list[str]:
    changed_fields: list[str] = []
    for field, raw_val in updates.items():
        val = _normalize_supplier_field(field, raw_val)
        if getattr(supplier, field) != val:
            setattr(supplier, field, val)
            changed_fields.append(field)
    return changed_fields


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

    changed_fields = _apply_supplier_updates(supplier, updates)

    if changed_fields:
        supplier.version += 1
        record_audit_event(
            db,
            entity_type="SUPPLIER",
            entity_id=supplier.id,
            action=AuditAction.SUPPLIER_UPDATED,
            actor_user_id=actor.id,
            details={"changed_fields": changed_fields, "status": supplier.status.value},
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

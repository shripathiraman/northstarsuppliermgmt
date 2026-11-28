"""Supplier management business logic."""

import uuid

from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models.enums import AuditAction, SupplierStatus
from app.models.supplier import Supplier
from app.models.user import User
from app.repositories.contract_repository import escape_like
from app.schemas.supplier import SupplierCreate, SupplierUpdate
from app.services.audit_service import record_audit_event


def _next_supplier_code(db: Session) -> str:
    seq_val = db.execute(text("SELECT nextval('northstar.supplier_code_seq')")).scalar_one()
    return f"SUP-{int(seq_val):04d}"


def _check_supplier_uniqueness(
    db: Session,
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
    if db.scalar(dup_stmt) is not None:
        raise AppError(
            409,
            "SUPPLIER_DUPLICATE",
            f"A supplier with this name already exists in {country}.",
        )

    if erp_reference:
        erp_stmt = select(Supplier.id).where(Supplier.erp_reference == erp_reference)
        if exclude_id is not None:
            erp_stmt = erp_stmt.where(Supplier.id != exclude_id)
        if db.scalar(erp_stmt) is not None:
            raise AppError(
                409,
                "ERP_REFERENCE_DUPLICATE",
                "This ERP reference is already assigned to another supplier.",
            )


def create_supplier(db: Session, payload: SupplierCreate, actor: User) -> Supplier:
    """Create a new supplier and record SUPPLIER_CREATED."""
    _check_supplier_uniqueness(
        db,
        name=payload.name.strip(),
        country=payload.country,
        erp_reference=payload.erp_reference,
    )
    supplier = Supplier(
        supplier_code=_next_supplier_code(db),
        name=payload.name.strip(),
        country=payload.country,
        category=payload.category.strip(),
        erp_reference=payload.erp_reference,
        contact_name=payload.contact_name,
        contact_email=str(payload.contact_email) if payload.contact_email else None,
        status=SupplierStatus.ACTIVE,
    )
    db.add(supplier)
    db.flush()

    record_audit_event(
        db,
        entity_type="SUPPLIER",
        entity_id=supplier.id,
        action=AuditAction.SUPPLIER_CREATED,
        actor_user_id=actor.id,
        details={"supplier_code": supplier.supplier_code, "name": supplier.name},
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        msg = str(exc.orig)
        if "erp_reference" in msg:
            raise AppError(409, "ERP_REFERENCE_DUPLICATE", "This ERP reference already exists.") from exc
        raise AppError(409, "SUPPLIER_DUPLICATE", "Duplicate supplier.") from exc

    db.refresh(supplier)
    return supplier


def list_suppliers(
    db: Session,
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

    total = db.scalar(select(func.count(Supplier.id)).where(*filters)) or 0
    items = list(
        db.scalars(
            select(Supplier)
            .where(*filters)
            .order_by(Supplier.supplier_code.asc())
            .offset((page - 1) * size)
            .limit(size)
        ).all()
    )
    return items, int(total)


def get_supplier(db: Session, supplier_id: uuid.UUID) -> Supplier:
    """Return a supplier by ID or raise 404 SUPPLIER_NOT_FOUND."""
    supplier = db.get(Supplier, supplier_id)
    if supplier is None:
        raise AppError(404, "SUPPLIER_NOT_FOUND", "Supplier not found.")
    return supplier


def update_supplier(
    db: Session,
    supplier_id: uuid.UUID,
    payload: SupplierUpdate,
    actor: User,
) -> Supplier:
    """Partially update or deactivate a supplier."""
    supplier = get_supplier(db, supplier_id)
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return supplier

    new_name = updates.get("name", supplier.name).strip()
    new_country = updates.get("country", supplier.country)
    new_erp = updates["erp_reference"] if "erp_reference" in updates else supplier.erp_reference
    _check_supplier_uniqueness(
        db,
        name=new_name,
        country=new_country,
        erp_reference=new_erp,
        exclude_id=supplier.id,
    )

    changed_fields: list[str] = []
    for field, val in updates.items():
        if field == "name" and val is not None:
            val = val.strip()
        elif field == "category" and val is not None:
            val = val.strip()
        elif field == "contact_email" and val is not None:
            val = str(val)
        if getattr(supplier, field) != val:
            setattr(supplier, field, val)
            changed_fields.append(field)

    if changed_fields:
        record_audit_event(
            db,
            entity_type="SUPPLIER",
            entity_id=supplier.id,
            action=AuditAction.SUPPLIER_UPDATED,
            actor_user_id=actor.id,
            details={"changed_fields": changed_fields, "status": supplier.status.value},
        )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        msg = str(exc.orig)
        if "erp_reference" in msg:
            raise AppError(409, "ERP_REFERENCE_DUPLICATE", "This ERP reference already exists.") from exc
        raise AppError(409, "SUPPLIER_DUPLICATE", "Duplicate supplier.") from exc

    db.refresh(supplier)
    return supplier

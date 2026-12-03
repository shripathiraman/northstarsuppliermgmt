"""Business logic for managed documents (contract attachments, supplier compliance, library)."""

import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.buckets import business_today
from app.contracts.models import Contract
from app.contracts.repository import require_visible_contract
from app.contracts.version_service import PDF_MIME
from app.core.audit import record_audit_event, record_permission_denied
from app.core.concurrency import check_expected_version
from app.core.enums import (
    DOC_TYPES_BY_OWNER,
    EXPIRY_REQUIRED_DOC_TYPES,
    AuditAction,
    DocumentOwnerType,
    DocumentStatus,
    DocumentType,
    ExtractionStatus,
    UserRole,
)
from app.core.exceptions import AppError
from app.core.storage import StorageFileNotFoundError
from app.documents import repository as repo
from app.documents.models import Document, DocumentVersion
from app.documents.schemas import (
    DocumentAuditEventOut,
    DocumentDetailOut,
    DocumentListItemOut,
    DocumentSearchHitOut,
    DocumentUpdate,
    DocumentVersionOut,
)
from app.users.models import User


def _owner_label(doc: Document) -> str:
    if doc.owner_type == DocumentOwnerType.CONTRACT and doc.contract is not None:
        return f"{doc.contract.contract_ref} · {doc.contract.title}"
    if doc.owner_type == DocumentOwnerType.SUPPLIER and doc.supplier is not None:
        return doc.supplier.name
    return "Library"


def to_list_item(doc: Document) -> DocumentListItemOut:
    """Map a Document ORM instance to DocumentListItemOut."""
    current = next(
        (v for v in doc.versions if v.version_no == doc.current_version_no),
        doc.versions[0] if doc.versions else None,
    )
    return DocumentListItemOut(
        id=doc.id,
        owner_type=doc.owner_type,
        contract_id=doc.contract_id,
        supplier_id=doc.supplier_id,
        owner_label=_owner_label(doc),
        doc_type=doc.doc_type,
        title=doc.title,
        description=doc.description,
        expiry_date=doc.expiry_date,
        status=doc.status,
        archived_reason=doc.archived_reason,
        current_version_no=doc.current_version_no,
        current_version=DocumentVersionOut.model_validate(current) if current else None,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
        version=doc.version,
    )


async def to_detail(db: AsyncSession, doc: Document) -> DocumentDetailOut:
    """Map a Document ORM instance to DocumentDetailOut with version history and audit trail."""
    base = to_list_item(doc)
    version_ids = [v.id for v in doc.versions]
    events = await repo.list_document_audit_events(db, doc.id, version_ids)
    audit_out = [
        DocumentAuditEventOut(
            id=ev.id,
            action=ev.action,
            actor_name=ev.actor.full_name if ev.actor else "System",
            occurred_at=ev.occurred_at,
            details=ev.details or {},
        )
        for ev in events
    ]
    return DocumentDetailOut(
        **base.model_dump(exclude={"current_version"}),
        current_version=base.current_version,
        versions=[DocumentVersionOut.model_validate(v) for v in doc.versions],
        audit_events=audit_out,
    )


async def _ensure_write_permission(
    db: AsyncSession,
    *,
    actor: User,
    owner_type: DocumentOwnerType,
    contract: Contract | None,
    method: str,
    path: str,
    entity_id: uuid.UUID | None = None,
) -> None:
    if owner_type in {DocumentOwnerType.LIBRARY, DocumentOwnerType.SUPPLIER}:
        allowed = actor.role in {UserRole.PROCUREMENT, UserRole.ADMIN}
        reason = f"{owner_type.value} documents require PROCUREMENT or ADMIN role"
    else:
        allowed = actor.role in {UserRole.PROCUREMENT, UserRole.ADMIN} or (
            contract is not None and contract.owner_user_id == actor.id
        )
        reason = "Contract attachments require PROCUREMENT, ADMIN, or the contract owner"

    if not allowed:
        await record_permission_denied(
            db,
            actor=actor,
            method=method,
            path=path,
            status_code=403,
            error_code="FORBIDDEN",
            reason=reason,
            entity_type="DOCUMENT",
            entity_id=entity_id,
            contract_id=contract.id if contract else None,
        )
        await db.commit()
        raise AppError(403, "FORBIDDEN", "You do not have permission to modify this document.")


async def list_documents(
    db: AsyncSession,
    user: User,
    *,
    owner_type: DocumentOwnerType | None = None,
    doc_types: list[DocumentType] | None = None,
    contract_id: uuid.UUID | None = None,
    supplier_id: uuid.UUID | None = None,
    expiring_within_days: int | None = None,
    include_archived: bool = False,
    q: str | None = None,
    page: int = 1,
    size: int = 25,
) -> tuple[list[DocumentListItemOut], int]:
    """List visible documents with filters and pagination."""
    rows, total = await repo.list_documents(
        db,
        user,
        owner_type=owner_type,
        doc_types=doc_types,
        contract_id=contract_id,
        supplier_id=supplier_id,
        expiring_within_days=expiring_within_days,
        include_archived=include_archived,
        q=q,
        today=business_today(),
        page=page,
        size=size,
    )
    return [to_list_item(doc) for doc in rows], total


PreReadUpload = tuple[str, str, bytes, str]


async def _validate_and_resolve_owner(
    db: AsyncSession,
    *,
    actor: User,
    owner_type: DocumentOwnerType,
    contract_id: uuid.UUID | None,
    supplier_id: uuid.UUID | None,
    doc_type: DocumentType,
    expiry_date: date | None,
    method: str,
    path: str,
) -> Contract | None:
    if doc_type not in DOC_TYPES_BY_OWNER[owner_type]:
        raise AppError(
            422,
            "INVALID_DOCUMENT_TYPE",
            f"Document type {doc_type.value} is not valid for owner {owner_type.value}.",
            details=[{"field": "doc_type", "issue": "type does not match owner_type"}],
        )

    if doc_type in EXPIRY_REQUIRED_DOC_TYPES and expiry_date is None:
        raise AppError(
            422,
            "EXPIRY_DATE_REQUIRED",
            f"{doc_type.value} requires an expiry date.",
            details=[{"field": "expiry_date", "issue": "required for this document type"}],
        )

    if owner_type == DocumentOwnerType.CONTRACT:
        if contract_id is None or supplier_id is not None:
            raise AppError(
                422,
                "INVALID_OWNER",
                "CONTRACT documents require contract_id and must not set supplier_id.",
                details=[{"field": "contract_id", "issue": "required"}],
            )
        return await require_visible_contract(
            db, actor, contract_id, path=path, method=method
        )

    if owner_type == DocumentOwnerType.SUPPLIER:
        if supplier_id is None or contract_id is not None:
            raise AppError(
                422,
                "INVALID_OWNER",
                "SUPPLIER documents require supplier_id and must not set contract_id.",
                details=[{"field": "supplier_id", "issue": "required"}],
            )
        supplier = await repo.get_supplier_by_id(db, supplier_id)
        if supplier is None:
            raise AppError(404, "SUPPLIER_NOT_FOUND", "Supplier not found.")
        return None

    if contract_id is not None or supplier_id is not None:
        raise AppError(
            422,
            "INVALID_OWNER",
            "LIBRARY documents must not set contract_id or supplier_id.",
            details=[{"field": "owner_type", "issue": "must have no owner FK"}],
        )
    return None


async def create_document(
    db: AsyncSession,
    *,
    actor: User,
    owner_type: DocumentOwnerType,
    contract_id: uuid.UUID | None,
    supplier_id: uuid.UUID | None,
    doc_type: DocumentType,
    title: str,
    description: str | None,
    expiry_date: date | None,
    note: str | None,
    acknowledge_duplicate: bool,
    pre_read: PreReadUpload,
    method: str,
    path: str,
) -> Document:
    """Validate ownership, role permissions, type rules, duplicates, and create v1."""
    contract = await _validate_and_resolve_owner(
        db,
        actor=actor,
        owner_type=owner_type,
        contract_id=contract_id,
        supplier_id=supplier_id,
        doc_type=doc_type,
        expiry_date=expiry_date,
        method=method,
        path=path,
    )

    await _ensure_write_permission(
        db,
        actor=actor,
        owner_type=owner_type,
        contract=contract,
        method=method,
        path=path,
    )

    safe_name, content, mime_type, sha256 = pre_read

    dup_id = await repo.find_duplicate_document_id(
        db,
        actor,
        owner_type=owner_type,
        contract_id=contract_id,
        supplier_id=supplier_id,
        sha256=sha256,
    )
    if dup_id is not None and not acknowledge_duplicate:
        raise AppError(
            409,
            "DUPLICATE_FILE",
            "An identical file already exists for this owner.",
            details=[{"field": "file", "issue": f"existing_document_id:{dup_id}"}],
        )

    doc = Document(
        owner_type=owner_type,
        contract_id=contract_id,
        supplier_id=supplier_id,
        doc_type=doc_type,
        title=title.strip(),
        description=description.strip() if description else None,
        expiry_date=expiry_date,
        status=DocumentStatus.ACTIVE,
        current_version_no=1,
        created_by=actor.id,
        version=1,
    )
    db.add(doc)
    await db.flush()

    ver = DocumentVersion(
        document_id=doc.id,
        version_no=1,
        file_name=safe_name,
        mime_type=mime_type,
        size_bytes=len(content),
        sha256=sha256,
        note=note.strip() if note else None,
        uploaded_by=actor.id,
        extraction_status=ExtractionStatus.PENDING,
    )
    db.add(ver)
    await db.flush()

    await repo.store_document_file(db, ver.id, content)

    details: dict[str, Any] = {
        "owner_type": owner_type.value,
        "doc_type": doc_type.value,
        "version_no": 1,
        "file_name": safe_name,
        "sha256": sha256,
    }
    if acknowledge_duplicate and dup_id is not None:
        details["duplicate_acknowledged"] = True
        details["duplicate_of_document_id"] = str(dup_id)

    record_audit_event(
        db,
        entity_type="DOCUMENT",
        entity_id=doc.id,
        contract_id=contract_id,
        action=AuditAction.DOCUMENT_CREATED,
        actor_user_id=actor.id,
        details=details,
    )
    await db.flush()

    return await repo.require_visible_document(db, actor, doc.id, path=path, method=method)


async def update_document(
    db: AsyncSession,
    *,
    doc: Document,
    payload: DocumentUpdate,
    actor: User,
    expected_version: int | None,
    method: str,
    path: str,
) -> Document:
    """Update document metadata with optimistic locking."""
    await _ensure_write_permission(
        db,
        actor=actor,
        owner_type=doc.owner_type,
        contract=doc.contract,
        method=method,
        path=path,
        entity_id=doc.id,
    )
    if doc.status == DocumentStatus.ARCHIVED:
        raise AppError(409, "DOCUMENT_ARCHIVED", "Archived documents cannot be modified.")

    check_expected_version(
        doc.version,
        expected_version,
        entity_label="Document",
        error_code="DOCUMENT_VERSION_CONFLICT",
    )

    changed: dict[str, Any] = {}
    if payload.title is not None and payload.title.strip() != doc.title:
        doc.title = payload.title.strip()
        changed["title"] = doc.title
    if "description" in payload.model_fields_set:
        new_desc = payload.description.strip() if payload.description else None
        if new_desc != doc.description:
            doc.description = new_desc
            changed["description"] = new_desc
    if "expiry_date" in payload.model_fields_set:
        if doc.doc_type in EXPIRY_REQUIRED_DOC_TYPES and payload.expiry_date is None:
            raise AppError(
                422,
                "EXPIRY_DATE_REQUIRED",
                f"{doc.doc_type.value} requires an expiry date.",
                details=[{"field": "expiry_date", "issue": "required for this document type"}],
            )
        if payload.expiry_date != doc.expiry_date:
            doc.expiry_date = payload.expiry_date
            changed["expiry_date"] = payload.expiry_date.isoformat() if payload.expiry_date else None

    doc.version += 1
    record_audit_event(
        db,
        entity_type="DOCUMENT",
        entity_id=doc.id,
        contract_id=doc.contract_id,
        action=AuditAction.DOCUMENT_UPDATED,
        actor_user_id=actor.id,
        details={"changed": changed},
    )
    await db.commit()
    return await repo.require_visible_document(db, actor, doc.id, path=path, method=method)


async def upload_document_version(
    db: AsyncSession,
    *,
    doc: Document,
    actor: User,
    expected_version: int | None,
    note: str | None,
    acknowledge_duplicate: bool,
    pre_read: PreReadUpload,
    method: str,
    path: str,
) -> tuple[Document, DocumentVersion]:
    """Upload a new version of an active document, superseding the previous version."""
    await _ensure_write_permission(
        db,
        actor=actor,
        owner_type=doc.owner_type,
        contract=doc.contract,
        method=method,
        path=path,
        entity_id=doc.id,
    )
    if doc.status == DocumentStatus.ARCHIVED:
        raise AppError(409, "DOCUMENT_ARCHIVED", "Archived documents cannot receive new versions.")

    check_expected_version(
        doc.version,
        expected_version,
        entity_label="Document",
        error_code="DOCUMENT_VERSION_CONFLICT",
    )

    safe_name, content, mime_type, sha256 = pre_read
    dup_id = await repo.find_duplicate_document_id(
        db,
        actor,
        owner_type=doc.owner_type,
        contract_id=doc.contract_id,
        supplier_id=doc.supplier_id,
        sha256=sha256,
        exclude_document_id=doc.id,
    )
    if dup_id is not None and not acknowledge_duplicate:
        raise AppError(
            409,
            "DUPLICATE_FILE",
            "An identical file already exists for this owner.",
            details=[{"field": "file", "issue": f"existing_document_id:{dup_id}"}],
        )

    now = datetime.now(UTC)
    for existing_ver in doc.versions:
        if existing_ver.superseded_at is None:
            existing_ver.superseded_at = now

    next_no = doc.current_version_no + 1
    doc.current_version_no = next_no
    doc.version += 1

    new_ver = DocumentVersion(
        document_id=doc.id,
        version_no=next_no,
        file_name=safe_name,
        mime_type=mime_type,
        size_bytes=len(content),
        sha256=sha256,
        note=note.strip() if note else None,
        uploaded_by=actor.id,
        extraction_status=ExtractionStatus.PENDING,
    )
    db.add(new_ver)
    await db.flush()
    await repo.store_document_file(db, new_ver.id, content)

    details: dict[str, Any] = {
        "version_no": next_no,
        "file_name": safe_name,
        "sha256": sha256,
    }
    if acknowledge_duplicate and dup_id is not None:
        details["duplicate_acknowledged"] = True
        details["duplicate_of_document_id"] = str(dup_id)

    record_audit_event(
        db,
        entity_type="DOCUMENT",
        entity_id=doc.id,
        contract_id=doc.contract_id,
        action=AuditAction.DOCUMENT_VERSION_UPLOADED,
        actor_user_id=actor.id,
        details=details,
    )
    await db.flush()
    refreshed = await repo.require_visible_document(db, actor, doc.id, path=path, method=method)
    return refreshed, new_ver


async def archive_document(
    db: AsyncSession,
    *,
    doc: Document,
    reason: str,
    actor: User,
    expected_version: int | None,
    method: str,
    path: str,
) -> Document:
    """Archive a document (PROCUREMENT/ADMIN only, reason required)."""
    if actor.role not in {UserRole.PROCUREMENT, UserRole.ADMIN}:
        await record_permission_denied(
            db,
            actor=actor,
            method=method,
            path=path,
            status_code=403,
            error_code="FORBIDDEN",
            reason="Archiving documents requires PROCUREMENT or ADMIN role",
            entity_type="DOCUMENT",
            entity_id=doc.id,
            contract_id=doc.contract_id,
        )
        await db.commit()
        raise AppError(403, "FORBIDDEN", "Only Procurement or Admin can archive documents.")

    if doc.status == DocumentStatus.ARCHIVED:
        raise AppError(409, "DOCUMENT_ALREADY_ARCHIVED", "Document is already archived.")

    check_expected_version(
        doc.version,
        expected_version,
        entity_label="Document",
        error_code="DOCUMENT_VERSION_CONFLICT",
    )

    doc.status = DocumentStatus.ARCHIVED
    doc.archived_reason = reason.strip()
    doc.version += 1

    record_audit_event(
        db,
        entity_type="DOCUMENT",
        entity_id=doc.id,
        contract_id=doc.contract_id,
        action=AuditAction.DOCUMENT_ARCHIVED,
        actor_user_id=actor.id,
        details={"reason": doc.archived_reason},
    )
    await db.commit()
    return await repo.require_visible_document(db, actor, doc.id, path=path, method=method)


async def open_document_version_file(
    db: AsyncSession,
    *,
    doc: Document,
    version_id: uuid.UUID,
    actor: User,
) -> tuple[DocumentVersion, bytes, str]:
    """Load file bytes for a document version and record DOCUMENT_VIEWED audit event."""
    version = next((v for v in doc.versions if v.id == version_id), None)
    if version is None:
        raise AppError(404, "VERSION_NOT_FOUND", "Document version not found.")

    try:
        content = await repo.load_document_file(db, version.id)
    except StorageFileNotFoundError as exc:
        raise AppError(404, "FILE_NOT_FOUND", "Document file bytes not found.") from exc

    record_audit_event(
        db,
        entity_type="DOCUMENT",
        entity_id=doc.id,
        contract_id=doc.contract_id,
        action=AuditAction.DOCUMENT_VIEWED,
        actor_user_id=actor.id,
        details={"version_id": str(version.id), "version_no": version.version_no},
    )
    await db.commit()
    disposition = "inline" if version.mime_type == PDF_MIME else "attachment"
    return version, content, disposition


def build_snippet(text: str, query: str, *, max_len: int = 240) -> str:
    """Extract a snippet up to max_len chars centered around the first match of query."""
    clean = " ".join(text.split())
    if len(clean) <= max_len:
        return clean

    idx = clean.lower().find(query.strip().lower())
    if idx < 0:
        return clean[: max_len - 3].rstrip() + "..."

    half = max_len // 2
    start = max(0, idx - half)
    end = start + max_len
    if end > len(clean):
        end = len(clean)
        start = max(0, end - max_len)

    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(clean) else ""
    budget = max_len - len(prefix) - len(suffix)
    slice_end = min(len(clean), start + budget)
    return f"{prefix}{clean[start:slice_end].strip()}{suffix}"


async def search_documents(
    db: AsyncSession,
    *,
    user: User,
    query: str,
    limit: int = 25,
) -> list[DocumentSearchHitOut]:
    """Keyword search across visible current documents and contract agreements."""
    cleaned = query.strip()
    if len(cleaned) < 3:
        raise AppError(
            422,
            "SEARCH_QUERY_TOO_SHORT",
            "Search query must be at least 3 characters.",
            details=[{"field": "q", "issue": "minimum 3 characters"}],
        )

    rows = await repo.search_document_texts(db, user, query=cleaned, limit=limit)
    hits = [
        DocumentSearchHitOut(
            source_kind=row["source_kind"],
            document_id=row["document_id"],
            contract_id=row["contract_id"],
            version_id=row["version_id"],
            title=row["title"],
            owner_label=row["owner_label"],
            version_no=row["version_no"],
            version_status=row.get("version_status"),
            page_no=row["page_no"],
            section=row["section"],
            snippet=build_snippet(row["text"], cleaned),
        )
        for row in rows
    ]

    record_audit_event(
        db,
        entity_type="DOCUMENT_SEARCH",
        entity_id=user.id,
        action=AuditAction.DOCUMENT_SEARCHED,
        actor_user_id=user.id,
        details={"query_length": len(cleaned), "result_count": len(hits)},
    )
    await db.commit()
    return hits

"""Database repository for managed documents (SQL visibility, queries, and storage)."""

import uuid
from datetime import date, timedelta

from sqlalchemy import and_, exists, func, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, joinedload, selectinload

from app.contracts.models import Contract, ContractVersion
from app.contracts.repository import visibility_predicate
from app.core.audit import AuditEvent, record_permission_denied
from app.core.database import escape_like
from app.core.enums import (
    DocumentOwnerType,
    DocumentSourceKind,
    DocumentStatus,
    DocumentType,
    UserRole,
)
from app.core.exceptions import AppError
from app.core.storage import StorageFileNotFoundError
from app.documents.models import Document, DocumentFile, DocumentText, DocumentVersion
from app.suppliers.models import Supplier
from app.users.models import User


def document_visibility_predicate(user: User):
    """SQL visibility predicate for managed documents (M1, M3, M8)."""
    contract_visible = exists(
        select(Contract.id)
        .where(
            Contract.id == Document.contract_id,
            visibility_predicate(user),
        )
        .correlate(Document)
    )
    if user.role in {UserRole.PROCUREMENT, UserRole.FINANCE, UserRole.ADMIN}:
        supplier_visible = true()
    else:
        supplier_visible = Document.doc_type != DocumentType.FINANCIAL_STATEMENT

    return or_(
        Document.owner_type == DocumentOwnerType.LIBRARY,
        and_(Document.owner_type == DocumentOwnerType.SUPPLIER, supplier_visible),
        and_(Document.owner_type == DocumentOwnerType.CONTRACT, contract_visible),
    )


async def require_visible_document(
    db: AsyncSession,
    user: User,
    document_id: uuid.UUID,
    *,
    path: str,
    method: str,
) -> Document:
    """Fetch a visible document or record PERMISSION_DENIED and raise 404."""
    doc = await db.scalar(
        select(Document)
        .options(
            joinedload(Document.contract),
            joinedload(Document.supplier),
            selectinload(Document.versions).joinedload(DocumentVersion.uploader),
        )
        .where(Document.id == document_id, document_visibility_predicate(user))
    )
    if doc is not None:
        return doc

    exists_at_all = await db.scalar(select(Document.id).where(Document.id == document_id))
    if exists_at_all is not None:
        await record_permission_denied(
            db,
            actor=user,
            method=method,
            path=path,
            status_code=404,
            error_code="DOCUMENT_NOT_FOUND",
            reason="Document is not visible to the current user",
            entity_type="DOCUMENT",
            entity_id=document_id,
        )
        await db.commit()

    raise AppError(404, "DOCUMENT_NOT_FOUND", "Document not found.")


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
    today: date | None = None,
    page: int = 1,
    size: int = 25,
) -> tuple[list[Document], int]:
    """Return paginated visible documents matching filters."""
    conditions = [document_visibility_predicate(user)]

    if not (include_archived and user.role in {UserRole.PROCUREMENT, UserRole.ADMIN}):
        conditions.append(Document.status == DocumentStatus.ACTIVE)

    if owner_type is not None:
        conditions.append(Document.owner_type == owner_type)
    if doc_types:
        conditions.append(Document.doc_type.in_(doc_types))
    if contract_id is not None:
        conditions.append(Document.contract_id == contract_id)
    if supplier_id is not None:
        conditions.append(Document.supplier_id == supplier_id)
    if expiring_within_days is not None and today is not None:
        cutoff = today + timedelta(days=expiring_within_days)
        conditions.append(Document.expiry_date.is_not(None))
        conditions.append(Document.expiry_date <= cutoff)

    if q and q.strip():
        pattern = f"%{escape_like(q.strip())}%"
        version_match = exists(
            select(DocumentVersion.id).where(
                DocumentVersion.document_id == Document.id,
                DocumentVersion.version_no == Document.current_version_no,
                DocumentVersion.file_name.ilike(pattern, escape="\\"),
            )
        )
        conditions.append(
            or_(
                Document.title.ilike(pattern, escape="\\"),
                Document.description.ilike(pattern, escape="\\"),
                version_match,
            )
        )

    total = int(
        (await db.scalar(select(func.count(Document.id)).where(*conditions))) or 0
    )

    stmt = (
        select(Document)
        .options(
            joinedload(Document.contract),
            joinedload(Document.supplier),
            selectinload(Document.versions).joinedload(DocumentVersion.uploader),
        )
        .where(*conditions)
        .order_by(Document.updated_at.desc(), Document.created_at.desc())
        .offset((page - 1) * size)
        .limit(size)
    )
    rows = list((await db.scalars(stmt)).unique().all())
    return rows, total


async def find_duplicate_document_id(
    db: AsyncSession,
    user: User,
    *,
    owner_type: DocumentOwnerType,
    contract_id: uuid.UUID | None,
    supplier_id: uuid.UUID | None,
    sha256: str,
    exclude_document_id: uuid.UUID | None = None,
) -> uuid.UUID | None:
    """Return an active visible document ID on the same owner that already has this sha256."""
    conditions = [
        Document.status == DocumentStatus.ACTIVE,
        Document.owner_type == owner_type,
        DocumentVersion.sha256 == sha256,
        document_visibility_predicate(user),
    ]
    if owner_type == DocumentOwnerType.CONTRACT:
        conditions.append(Document.contract_id == contract_id)
    elif owner_type == DocumentOwnerType.SUPPLIER:
        conditions.append(Document.supplier_id == supplier_id)
    if exclude_document_id is not None:
        conditions.append(Document.id != exclude_document_id)

    stmt = (
        select(Document.id)
        .join(DocumentVersion, DocumentVersion.document_id == Document.id)
        .where(*conditions)
        .limit(1)
    )
    return await db.scalar(stmt)


async def list_document_audit_events(
    db: AsyncSession, document_id: uuid.UUID, version_ids: list[uuid.UUID]
) -> list[AuditEvent]:
    """Load append-only audit events for a document and its versions."""
    filters = [
        and_(AuditEvent.entity_type == "DOCUMENT", AuditEvent.entity_id == document_id)
    ]
    if version_ids:
        filters.append(
            and_(
                AuditEvent.entity_type == "DOCUMENT_VERSION",
                AuditEvent.entity_id.in_(version_ids),
            )
        )
    return list(
        (
            await db.scalars(
                select(AuditEvent)
                .options(joinedload(AuditEvent.actor))
                .where(or_(*filters))
                .order_by(AuditEvent.occurred_at.desc())
            )
        ).all()
    )


async def store_document_file(
    db: AsyncSession, version_id: uuid.UUID, content: bytes
) -> DocumentFile:
    """Persist binary content in northstar.document_files."""
    record = DocumentFile(version_id=version_id, content=content)
    db.add(record)
    await db.flush()
    return record


async def load_document_file(db: AsyncSession, version_id: uuid.UUID) -> bytes:
    """Read binary content from northstar.document_files or raise StorageFileNotFoundError."""
    content = await db.scalar(
        select(DocumentFile.content).where(DocumentFile.version_id == version_id)
    )
    if content is None:
        raise StorageFileNotFoundError(f"Missing document file for version: {version_id}")
    return content


async def get_supplier_by_id(db: AsyncSession, supplier_id: uuid.UUID) -> Supplier | None:
    """Return Supplier by ID or None."""
    return await db.scalar(select(Supplier).where(Supplier.id == supplier_id))


async def search_document_texts(
    db: AsyncSession,
    user: User,
    *,
    query: str,
    limit: int = 25,
) -> list[dict]:
    """Search extracted text of visible current document and agreement versions."""
    pattern = f"%{escape_like(query.strip())}%"

    doc_stmt = (
        select(
            DocumentText.source_kind,
            Document.id.label("document_id"),
            Document.contract_id.label("contract_id"),
            DocumentVersion.id.label("version_id"),
            Document.title.label("title"),
            Document.owner_type.label("owner_type"),
            Contract.contract_ref.label("contract_ref"),
            Contract.title.label("contract_title"),
            Supplier.name.label("supplier_name"),
            DocumentVersion.version_no.label("version_no"),
            DocumentText.page_no.label("page_no"),
            DocumentText.section.label("section"),
            DocumentText.text.label("text"),
        )
        .join(DocumentVersion, DocumentText.document_version_id == DocumentVersion.id)
        .join(Document, DocumentVersion.document_id == Document.id)
        .outerjoin(Contract, Document.contract_id == Contract.id)
        .outerjoin(Supplier, Document.supplier_id == Supplier.id)
        .where(
            DocumentText.source_kind == DocumentSourceKind.DOCUMENT_VERSION,
            Document.status == DocumentStatus.ACTIVE,
            DocumentVersion.version_no == Document.current_version_no,
            document_visibility_predicate(user),
            DocumentText.text.ilike(pattern, escape="\\"),
        )
        .order_by(Document.updated_at.desc(), DocumentText.page_no.asc().nulls_last())
        .limit(limit)
    )

    latest_cv_alias = aliased(ContractVersion)
    latest_cv_subq = (
        select(latest_cv_alias.id)
        .where(latest_cv_alias.contract_id == Contract.id)
        .order_by(latest_cv_alias.version_no.desc())
        .limit(1)
        .correlate(Contract)
        .scalar_subquery()
    )

    cv_stmt = (
        select(
            DocumentText.source_kind,
            Contract.id.label("contract_id"),
            ContractVersion.id.label("version_id"),
            Contract.title.label("title"),
            Contract.contract_ref.label("contract_ref"),
            Supplier.name.label("supplier_name"),
            ContractVersion.version_no.label("version_no"),
            ContractVersion.version_status.label("version_status"),
            ContractVersion.is_signed.label("is_signed"),
            DocumentText.page_no.label("page_no"),
            DocumentText.section.label("section"),
            DocumentText.text.label("text"),
        )
        .join(ContractVersion, DocumentText.contract_version_id == ContractVersion.id)
        .join(Contract, ContractVersion.contract_id == Contract.id)
        .join(Supplier, Contract.supplier_id == Supplier.id)
        .where(
            DocumentText.source_kind == DocumentSourceKind.CONTRACT_VERSION,
            ContractVersion.id == latest_cv_subq,
            visibility_predicate(user),
            DocumentText.text.ilike(pattern, escape="\\"),
        )
        .order_by(Contract.updated_at.desc(), DocumentText.page_no.asc().nulls_last())
        .limit(limit)
    )

    doc_rows = (await db.execute(doc_stmt)).mappings().all()
    cv_rows = (await db.execute(cv_stmt)).mappings().all()

    results: list[dict] = []
    for row in doc_rows:
        if row["owner_type"] == DocumentOwnerType.CONTRACT and row["contract_ref"]:
            owner_label = f"{row['contract_ref']} · {row['contract_title']}"
        elif row["owner_type"] == DocumentOwnerType.SUPPLIER and row["supplier_name"]:
            owner_label = row["supplier_name"]
        else:
            owner_label = "Library"
        results.append(
            {
                "source_kind": row["source_kind"],
                "document_id": row["document_id"],
                "contract_id": row["contract_id"],
                "version_id": row["version_id"],
                "title": row["title"],
                "owner_label": owner_label,
                "version_no": row["version_no"],
                "version_status": None,
                "page_no": row["page_no"],
                "section": row["section"],
                "text": row["text"],
            }
        )

    for row in cv_rows:
        raw_status = row["version_status"]
        status_str = raw_status.value if hasattr(raw_status, "value") else str(raw_status)
        version_status = "SIGNED" if row["is_signed"] else status_str
        results.append(
            {
                "source_kind": row["source_kind"],
                "document_id": None,
                "contract_id": row["contract_id"],
                "version_id": row["version_id"],
                "title": f"{row['contract_ref']} · {row['title']} (Agreement)",
                "owner_label": row["supplier_name"],
                "version_no": row["version_no"],
                "version_status": version_status,
                "page_no": row["page_no"],
                "section": row["section"],
                "text": row["text"],
            }
        )

    return results[:limit]

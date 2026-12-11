"""Contract version upload, validation, and streaming backed by PostgreSQL (BR-9, BR-10, AC-6, AC-9)."""

import asyncio
import hashlib
import io
import logging
import uuid
import zipfile
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.contracts.buckets import business_today
from app.contracts.config import get_contract_settings
from app.contracts.models import Contract, ContractVersion
from app.contracts.reviews import reset_completed_reviews
from app.core.audit import record_audit_event
from app.core.concurrency import check_expected_version
from app.core.enums import (
    AuditAction,
    ContractStatus,
    ReviewCyclePurpose,
    ReviewCycleStatus,
    VersionStatus,
)
from app.core.exceptions import AppError
from app.core.storage import (
    PostgresDocumentStorage,
    StorageFileNotFoundError,
    StorageUnavailableError,
)
from app.reviews.models import ReviewCycle
from app.users.models import User

logger = logging.getLogger(__name__)

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
CHUNK_SIZE = 65536


def get_storage() -> PostgresDocumentStorage:
    """Dependency returning the PostgreSQL document storage adapter."""
    return PostgresDocumentStorage()


def _sniff_mime_type_bytes(file_bytes: bytes) -> str:
    """Validate file contents via magic bytes (PDF header or DOCX zip structure)."""
    header = file_bytes[:8]
    if header.startswith(b"%PDF-"):
        return PDF_MIME

    if header.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(file_bytes), "r") as zf:
                if "word/document.xml" in zf.namelist():
                    return DOCX_MIME
        except zipfile.BadZipFile:
            pass

    raise AppError(
        415,
        "UNSUPPORTED_FILE_TYPE",
        "Only valid PDF and DOCX files are supported.",
    )


async def list_versions(db: AsyncSession, contract_id: uuid.UUID) -> list[ContractVersion]:
    """Return versions for a visible contract, newest first."""
    return list(
        (
            await db.scalars(
                select(ContractVersion)
                .options(joinedload(ContractVersion.uploader))
                .where(ContractVersion.contract_id == contract_id)
                .order_by(ContractVersion.version_no.desc())
            )
        ).all()
    )


async def _read_and_validate_upload(
    upload: UploadFile, max_bytes: int
) -> tuple[bytes, str, str]:
    """Read upload in chunks, enforce size and magic-byte rules, and compute SHA-256."""
    buf = bytearray()
    sha256_hash = hashlib.sha256()

    while chunk := await upload.read(CHUNK_SIZE):
        if len(buf) + len(chunk) > max_bytes:
            raise AppError(
                413,
                "FILE_TOO_LARGE",
                f"File exceeds maximum allowed size of {max_bytes} bytes.",
            )
        sha256_hash.update(chunk)
        buf.extend(chunk)

    if not buf:
        raise AppError(422, "EMPTY_FILE", "Uploaded file is empty (0 bytes).")

    file_bytes = bytes(buf)
    mime_type = await asyncio.to_thread(_sniff_mime_type_bytes, file_bytes)
    return file_bytes, mime_type, sha256_hash.hexdigest()


async def _validate_signed_upload_ready(db: AsyncSession, contract_id: uuid.UUID) -> None:
    """Require an approved ReviewCycle and an APPROVED version before uploading a signed copy."""
    has_approved_ver = await db.scalar(
        select(ContractVersion.id).where(
            ContractVersion.contract_id == contract_id,
            ContractVersion.version_status == VersionStatus.APPROVED,
        )
    )
    has_approved_cycle = await db.scalar(
        select(ReviewCycle.id).where(
            ReviewCycle.contract_id == contract_id,
            ReviewCycle.status == ReviewCycleStatus.APPROVED,
        )
    )
    if has_approved_ver is None or has_approved_cycle is None:
        raise AppError(
            422,
            "SIGNED_COPY_REQUIRES_APPROVAL",
            "A signed copy can only be uploaded after a review cycle and document version are approved.",
            details=[{"field": "is_signed", "issue": "approved review cycle and version required"}],
        )


async def _invalidate_stale_reviews_on_new_draft(
    db: AsyncSession, contract: Contract, actor: User
) -> list[dict[str, str]]:
    """Reset affected review steps when a new non-signed draft is uploaded."""
    return await reset_completed_reviews(
        db, contract, actor, new_version_uploaded=True
    )


async def validate_and_read_upload(upload: UploadFile) -> tuple[str, bytes, str, str]:
    """Validate upload filename, size, and magic bytes, returning (safe_name, bytes, mime, sha256)."""
    settings = get_contract_settings()
    safe_name = Path(upload.filename or "document").name or "document"
    file_bytes, mime_type, digest = await _read_and_validate_upload(
        upload, settings.max_upload_bytes
    )
    return safe_name, file_bytes, mime_type, digest


async def _activate_contract_on_signed_upload(
    db: AsyncSession,
    contract: Contract,
    signed_version: ContractVersion,
) -> None:
    """Handle O3: signed copy on approved INITIAL_APPROVAL contract transitions straight to ACTIVE.

    Also applies any approved RENEW cycle terms if signed renewal copy is uploaded.
    """
    prior_approved = list(
        (
            await db.scalars(
                select(ContractVersion).where(
                    ContractVersion.contract_id == contract.id,
                    ContractVersion.version_status == VersionStatus.APPROVED,
                    ContractVersion.id != signed_version.id,
                )
            )
        ).all()
    )
    for prev in prior_approved:
        prev.version_status = VersionStatus.SUPERSEDED
    await db.flush()
    signed_version.version_status = VersionStatus.APPROVED

    if contract.status in (ContractStatus.APPROVED, ContractStatus.SIGNED):
        initial_cycle = await db.scalar(
            select(ReviewCycle).where(
                ReviewCycle.contract_id == contract.id,
                ReviewCycle.purpose == ReviewCyclePurpose.INITIAL_APPROVAL,
                ReviewCycle.status == ReviewCycleStatus.APPROVED,
            )
        )
        if initial_cycle is not None or contract.status == ContractStatus.APPROVED:
            contract.status = ContractStatus.ACTIVE
            if contract.effective_date is None:
                contract.effective_date = business_today()
            contract.next_action_text = None
            contract.next_action_owner_id = None
            contract.next_action_due = None


async def _resolve_upload_bytes(
    upload: UploadFile | None,
    pre_read: tuple[str, bytes, str, str] | None,
) -> tuple[str, bytes, str, str]:
    if pre_read is not None:
        return pre_read
    if upload is not None:
        return await validate_and_read_upload(upload)
    raise ValueError("upload is required when pre_read is not provided")


async def upload_version(
    db: AsyncSession,
    *,
    contract_id: uuid.UUID,
    upload: UploadFile | None = None,
    version_status: VersionStatus,
    is_signed: bool = False,
    note: str | None,
    actor: User,
    storage: PostgresDocumentStorage,
    expected_version: int | None = None,
    commit: bool = True,
    pre_read: tuple[str, bytes, str, str] | None = None,
) -> ContractVersion:
    """Validate upload, assign consecutive version_no under row lock, and persist in PostgreSQL."""
    if version_status != VersionStatus.DRAFT:
        raise AppError(
            422,
            "VERSION_APPROVAL_REQUIRES_REVIEW",
            "Versions must be uploaded as DRAFT and approved through the review workflow.",
            details=[{"field": "version_status", "issue": "must be DRAFT"}],
        )

    contract_exists = await db.scalar(select(Contract.id).where(Contract.id == contract_id))
    if contract_exists is None:
        raise AppError(404, "CONTRACT_NOT_FOUND", "Contract not found.")

    safe_name, file_bytes, mime_type, digest = await _resolve_upload_bytes(upload, pre_read)

    # Lock contract row so concurrent uploads receive distinct consecutive version numbers (AC-9.7)
    contract = await db.scalar(
        select(Contract).where(Contract.id == contract_id).with_for_update()
    )
    if contract is None:
        raise AppError(404, "CONTRACT_NOT_FOUND", "Contract not found.")

    check_expected_version(
        contract.version,
        expected_version,
        entity_label="Contract",
        error_code="STALE_CONTRACT_VERSION",
    )

    reset_approvals: list[dict[str, str]] = []
    if is_signed:
        await _validate_signed_upload_ready(db, contract_id)
    else:
        reset_approvals = await _invalidate_stale_reviews_on_new_draft(db, contract, actor)

    max_vno = (
        await db.scalar(
            select(func.coalesce(func.max(ContractVersion.version_no), 0)).where(
                ContractVersion.contract_id == contract_id
            )
        )
        or 0
    )
    next_vno = int(max_vno) + 1
    contract.version += 1

    version = ContractVersion(
        contract_id=contract_id,
        version_no=next_vno,
        version_status=VersionStatus.DRAFT,
        is_signed=is_signed,
        file_name=safe_name,
        mime_type=mime_type,
        size_bytes=len(file_bytes),
        sha256=digest,
        note=note,
        uploaded_by=actor.id,
    )
    db.add(version)
    await db.flush()

    try:
        await storage.save(db, version.id, file_bytes)
    except StorageUnavailableError as exc:
        await db.rollback()
        logger.error("Document storage unavailable during version upload: %s", exc)
        raise AppError(503, "STORAGE_UNAVAILABLE", "Document storage is unavailable.") from exc

    if is_signed:
        await _activate_contract_on_signed_upload(db, contract, version)
    else:
        open_cycle = await db.scalar(
            select(ReviewCycle).where(
                ReviewCycle.contract_id == contract_id,
                ReviewCycle.status == ReviewCycleStatus.OPEN,
            )
        )
        if open_cycle is not None:
            open_cycle.contract_version_id = version.id

    details: dict[str, object] = {
        "version_no": next_vno,
        "version_status": version.version_status.value,
        "is_signed": is_signed,
        "file_name": safe_name,
    }
    if reset_approvals:
        details["reset_approvals"] = reset_approvals

    record_audit_event(
        db,
        entity_type="CONTRACT_VERSION",
        entity_id=version.id,
        contract_id=contract_id,
        action=AuditAction.SIGNED_COPY_UPLOADED if is_signed else AuditAction.VERSION_UPLOADED,
        actor_user_id=actor.id,
        details=details,
    )
    await db.flush()
    if commit:
        await db.commit()

    return await db.scalar(
        select(ContractVersion)
        .options(joinedload(ContractVersion.uploader))
        .where(ContractVersion.id == version.id)
    )  # type: ignore[return-value]


async def open_version_file(
    db: AsyncSession,
    *,
    contract_id: uuid.UUID,
    version_id: uuid.UUID,
    viewer: User,
    storage: PostgresDocumentStorage,
) -> tuple[ContractVersion, bytes]:
    """Fetch bytes from PostgreSQL storage for a visible contract and audit DOCUMENT_VIEWED."""
    version = await db.scalar(
        select(ContractVersion).where(
            ContractVersion.id == version_id,
            ContractVersion.contract_id == contract_id,
        )
    )
    if version is None:
        raise AppError(404, "VERSION_NOT_FOUND", "Contract version not found.")

    try:
        content = await storage.open(db, version.id)
    except StorageFileNotFoundError as exc:
        logger.error("Missing document bytes in DB for version %s", version.id)
        raise AppError(
            404,
            "FILE_NOT_FOUND",
            "Document unavailable – contact Procurement.",
        ) from exc
    except StorageUnavailableError as exc:
        logger.error("Document storage unavailable while reading version %s: %s", version.id, exc)
        raise AppError(503, "STORAGE_UNAVAILABLE", "Document storage is unavailable.") from exc

    record_audit_event(
        db,
        entity_type="CONTRACT_VERSION",
        entity_id=version.id,
        contract_id=contract_id,
        action=AuditAction.DOCUMENT_VIEWED,
        actor_user_id=viewer.id,
        details={"version_no": version.version_no, "file_name": version.file_name},
    )
    await db.commit()
    return version, content

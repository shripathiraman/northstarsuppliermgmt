"""Contract version upload, validation, and streaming backed by PostgreSQL (BR-9, BR-10, AC-6, AC-9)."""

import hashlib
import logging
import tempfile
import uuid
import zipfile
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.errors import AppError
from app.models.contract import Contract
from app.models.contract_approval import ContractApproval
from app.models.contract_version import ContractVersion
from app.models.enums import ApprovalStatus, AuditAction, ContractStatus, VersionStatus
from app.models.user import User
from app.repositories.contract_repository import require_visible_contract
from app.services.audit_service import record_audit_event
from app.services.concurrency_service import check_expected_version
from app.storage.postgres import (
    PostgresDocumentStorage,
    StorageFileNotFoundError,
    StorageUnavailableError,
)

logger = logging.getLogger(__name__)

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
CHUNK_SIZE = 65536


def get_storage() -> PostgresDocumentStorage:
    """Dependency returning the PostgreSQL document storage adapter."""
    return PostgresDocumentStorage()


def _sniff_mime_type(file_path: Path) -> str:
    """Validate file contents via magic bytes (PDF header or DOCX zip structure)."""
    with file_path.open("rb") as fh:
        header = fh.read(8)

    if header.startswith(b"%PDF-"):
        return PDF_MIME

    if header.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(file_path, "r") as zf:
                if "word/document.xml" in zf.namelist():
                    return DOCX_MIME
        except zipfile.BadZipFile:
            pass

    raise AppError(
        415,
        "UNSUPPORTED_FILE_TYPE",
        "Only valid PDF and DOCX files are supported.",
    )


def list_versions(db: Session, contract_id: uuid.UUID, viewer: User) -> list[ContractVersion]:
    """Return versions for a visible contract, newest first."""
    require_visible_contract(
        db, viewer, contract_id, path=f"/api/v1/contracts/{contract_id}/versions"
    )
    return list(
        db.scalars(
            select(ContractVersion)
            .options(joinedload(ContractVersion.uploader))
            .where(ContractVersion.contract_id == contract_id)
            .order_by(ContractVersion.version_no.desc())
        ).all()
    )


def _read_and_validate_upload(upload: UploadFile, max_bytes: int) -> tuple[bytes, str, str]:
    """Stream upload to a temp file, enforce size and magic-byte rules, and compute SHA-256."""
    temp_path: Path | None = None
    size_bytes = 0
    sha256_hash = hashlib.sha256()

    try:
        with tempfile.NamedTemporaryFile(delete=False) as tmp:
            temp_path = Path(tmp.name)
            while chunk := upload.file.read(CHUNK_SIZE):
                size_bytes += len(chunk)
                if size_bytes > max_bytes:
                    raise AppError(
                        413,
                        "FILE_TOO_LARGE",
                        f"File exceeds maximum allowed size of {max_bytes} bytes.",
                    )
                sha256_hash.update(chunk)
                tmp.write(chunk)

        if size_bytes == 0:
            raise AppError(422, "EMPTY_FILE", "Uploaded file is empty (0 bytes).")

        mime_type = _sniff_mime_type(temp_path)
        return temp_path.read_bytes(), mime_type, sha256_hash.hexdigest()
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink(missing_ok=True)


def _validate_signed_upload_ready(db: Session, contract_id: uuid.UUID) -> None:
    """Require completed reviews and an APPROVED version before uploading a signed copy."""
    has_approved = db.scalar(
        select(ContractVersion.id).where(
            ContractVersion.contract_id == contract_id,
            ContractVersion.version_status == VersionStatus.APPROVED,
        )
    )
    approvals = list(
        db.scalars(
            select(ContractApproval).where(ContractApproval.contract_id == contract_id)
        ).all()
    )
    if (
        has_approved is None
        or not approvals
        or any(a.status != ApprovalStatus.DONE for a in approvals)
    ):
        raise AppError(
            422,
            "SIGNED_COPY_REQUIRES_APPROVAL",
            "A signed copy can only be uploaded after all assigned reviews are completed and a version is approved.",
            details=[{"field": "is_signed", "issue": "reviews and approved version required"}],
        )


def _invalidate_stale_reviews_on_new_draft(
    db: Session, contract: Contract, actor: User
) -> list[dict[str, str]]:
    """Reset prior approval decisions when a new non-signed draft is uploaded."""
    if contract.status not in (
        ContractStatus.DRAFT,
        ContractStatus.IN_REVIEW,
        ContractStatus.APPROVED,
    ):
        return []

    stale_rows = list(
        db.scalars(
            select(ContractApproval)
            .where(
                ContractApproval.contract_id == contract.id,
                ContractApproval.status.in_([ApprovalStatus.DONE, ApprovalStatus.RETURNED]),
            )
            .order_by(ContractApproval.sequence.asc())
        ).all()
    )
    reset_approvals = [
        {
            "approval_id": str(row.id),
            "approver_user_id": str(row.approver_user_id),
            "approver_role": row.approver_role.value,
            "previous_status": row.status.value,
        }
        for row in stale_rows
    ]
    for row in stale_rows:
        row.status = ApprovalStatus.PENDING

    if contract.status == ContractStatus.APPROVED:
        contract.status = ContractStatus.IN_REVIEW
        record_audit_event(
            db,
            entity_type="CONTRACT",
            entity_id=contract.id,
            contract_id=contract.id,
            action=AuditAction.CONTRACT_UPDATED,
            actor_user_id=actor.id,
            details={"changed_fields": ["status"]},
        )
    return reset_approvals


def validate_and_read_upload(upload: UploadFile) -> tuple[str, bytes, str, str]:
    """Validate upload filename, size, and magic bytes, returning (safe_name, bytes, mime, sha256)."""
    settings = get_settings()
    safe_name = Path(upload.filename or "document").name or "document"
    file_bytes, mime_type, digest = _read_and_validate_upload(upload, settings.max_upload_bytes)
    return safe_name, file_bytes, mime_type, digest


def upload_version(
    db: Session,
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

    contract_exists = db.scalar(select(Contract.id).where(Contract.id == contract_id))
    if contract_exists is None:
        raise AppError(404, "CONTRACT_NOT_FOUND", "Contract not found.")

    if pre_read is not None:
        safe_name, file_bytes, mime_type, digest = pre_read
    elif upload is not None:
        safe_name, file_bytes, mime_type, digest = validate_and_read_upload(upload)
    else:
        raise ValueError("upload is required when pre_read is not provided")

    # Lock contract row so concurrent uploads receive distinct consecutive version numbers (AC-9.7)
    contract = db.scalar(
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
        _validate_signed_upload_ready(db, contract_id)
    else:
        reset_approvals = _invalidate_stale_reviews_on_new_draft(db, contract, actor)

    max_vno = (
        db.scalar(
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
    db.flush()

    try:
        storage.save(db, version.id, file_bytes)
    except StorageUnavailableError as exc:
        db.rollback()
        logger.error("Document storage unavailable during version upload: %s", exc)
        raise AppError(503, "STORAGE_UNAVAILABLE", "Document storage is unavailable.") from exc

    details: dict[str, object] = {
        "version_no": next_vno,
        "version_status": VersionStatus.DRAFT.value,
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
    db.flush()
    if commit:
        db.commit()

    return db.scalar(
        select(ContractVersion)
        .options(joinedload(ContractVersion.uploader))
        .where(ContractVersion.id == version.id)
    )  # type: ignore[return-value]


def open_version_file(
    db: Session,
    *,
    contract_id: uuid.UUID,
    version_id: uuid.UUID,
    viewer: User,
    storage: PostgresDocumentStorage,
) -> tuple[ContractVersion, bytes]:
    """Verify visibility, fetch bytes from PostgreSQL storage, and audit DOCUMENT_VIEWED."""
    require_visible_contract(
        db,
        viewer,
        contract_id,
        path=f"/api/v1/contracts/{contract_id}/versions/{version_id}/file",
    )

    version = db.scalar(
        select(ContractVersion).where(
            ContractVersion.id == version_id,
            ContractVersion.contract_id == contract_id,
        )
    )
    if version is None:
        raise AppError(404, "VERSION_NOT_FOUND", "Contract version not found.")

    try:
        content = storage.open(db, version.id)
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
    db.commit()
    return version, content

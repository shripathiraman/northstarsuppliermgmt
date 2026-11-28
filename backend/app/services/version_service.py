"""Contract version upload, validation, and streaming backed by PostgreSQL (BR-9, BR-10, AC-6, AC-9)."""

import hashlib
import logging
import tempfile
import uuid
import zipfile
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.errors import AppError
from app.models.contract import Contract
from app.models.contract_version import ContractVersion
from app.models.enums import AuditAction, VersionStatus
from app.models.user import User
from app.repositories.contract_repository import get_visible_contract
from app.services.audit_service import record_audit_event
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
    contract = get_visible_contract(db, viewer, contract_id)
    if contract is None:
        raise AppError(404, "CONTRACT_NOT_FOUND", "Contract not found.")
    return list(
        db.scalars(
            select(ContractVersion)
            .options(joinedload(ContractVersion.uploader))
            .where(ContractVersion.contract_id == contract_id)
            .order_by(ContractVersion.version_no.desc())
        ).all()
    )


def upload_version(
    db: Session,
    *,
    contract_id: uuid.UUID,
    upload: UploadFile,
    version_status: VersionStatus,
    note: str | None,
    actor: User,
    storage: PostgresDocumentStorage,
) -> ContractVersion:
    """Stream upload to temp file, validate type/size, assign version_no, and persist in PostgreSQL."""
    if version_status not in (VersionStatus.DRAFT, VersionStatus.APPROVED):
        raise AppError(
            422,
            "VALIDATION_ERROR",
            "version_status must be DRAFT or APPROVED.",
            details=[{"field": "version_status", "issue": "must be DRAFT or APPROVED"}],
        )

    contract_exists = db.scalar(select(Contract.id).where(Contract.id == contract_id))
    if contract_exists is None:
        raise AppError(404, "CONTRACT_NOT_FOUND", "Contract not found.")

    settings = get_settings()
    max_bytes = settings.max_upload_bytes
    safe_name = Path(upload.filename or "document").name or "document"

    temp_path: Path | None = None
    size_bytes = 0
    sha256_hash = hashlib.sha256()

    try:
        with tempfile.NamedTemporaryFile(delete=False) as tmp:
            temp_path = Path(tmp.name)
            while True:
                chunk = upload.file.read(CHUNK_SIZE)
                if not chunk:
                    break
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
        digest = sha256_hash.hexdigest()
        file_bytes = temp_path.read_bytes()

        # Lock contract row so concurrent uploads receive distinct consecutive version numbers (AC-9.7)
        locked_id = db.scalar(
            select(Contract.id).where(Contract.id == contract_id).with_for_update()
        )
        if locked_id is None:
            raise AppError(404, "CONTRACT_NOT_FOUND", "Contract not found.")

        max_vno = (
            db.scalar(
                select(func.coalesce(func.max(ContractVersion.version_no), 0)).where(
                    ContractVersion.contract_id == contract_id
                )
            )
            or 0
        )
        next_vno = int(max_vno) + 1

        if version_status == VersionStatus.APPROVED:
            db.execute(
                update(ContractVersion)
                .where(
                    ContractVersion.contract_id == contract_id,
                    ContractVersion.version_status == VersionStatus.APPROVED,
                )
                .values(version_status=VersionStatus.SUPERSEDED)
            )
            db.flush()

        version = ContractVersion(
            contract_id=contract_id,
            version_no=next_vno,
            version_status=version_status,
            file_name=safe_name,
            mime_type=mime_type,
            size_bytes=size_bytes,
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

        record_audit_event(
            db,
            entity_type="CONTRACT_VERSION",
            entity_id=version.id,
            contract_id=contract_id,
            action=AuditAction.VERSION_UPLOADED,
            actor_user_id=actor.id,
            details={
                "version_no": next_vno,
                "version_status": version_status.value,
                "file_name": safe_name,
            },
        )
        db.commit()

        return db.scalar(
            select(ContractVersion)
            .options(joinedload(ContractVersion.uploader))
            .where(ContractVersion.id == version.id)
        )  # type: ignore[return-value]
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink(missing_ok=True)


def open_version_file(
    db: Session,
    *,
    contract_id: uuid.UUID,
    version_id: uuid.UUID,
    viewer: User,
    storage: PostgresDocumentStorage,
) -> tuple[ContractVersion, bytes]:
    """Verify visibility, fetch bytes from PostgreSQL storage, and audit DOCUMENT_VIEWED."""
    contract = get_visible_contract(db, viewer, contract_id)
    if contract is None:
        raise AppError(404, "CONTRACT_NOT_FOUND", "Contract not found.")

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

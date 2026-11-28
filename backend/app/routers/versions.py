"""Contract document version routes (upload, history, view source)."""

import uuid

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_role
from app.db.session import get_db
from app.models.enums import UserRole, VersionStatus
from app.models.user import User
from app.schemas.contract import ContractVersionOut
from app.services import version_service
from app.services.version_service import PDF_MIME, get_storage
from app.storage.local import LocalFileStorage

router = APIRouter(prefix="/contracts/{contract_id}/versions", tags=["Versions", "Workspace"])
WRITE_ROLES = require_role(UserRole.PROCUREMENT, UserRole.ADMIN)


@router.get("", response_model=list[ContractVersionOut])
def list_contract_versions(
    contract_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ContractVersionOut]:
    """List document versions for a visible contract, newest first."""
    versions = version_service.list_versions(db, contract_id, current_user)
    return [ContractVersionOut.model_validate(v) for v in versions]


@router.post("", response_model=ContractVersionOut, status_code=status.HTTP_201_CREATED)
def upload_contract_version(
    contract_id: uuid.UUID,
    file: UploadFile = File(...),
    version_status: VersionStatus = Form(...),
    note: str | None = Form(default=None, max_length=500),
    current_user: User = Depends(WRITE_ROLES),
    db: Session = Depends(get_db),
    storage: LocalFileStorage = Depends(get_storage),
) -> ContractVersionOut:
    """Upload a PDF/DOCX document version (PROCUREMENT, ADMIN)."""
    version = version_service.upload_version(
        db,
        contract_id=contract_id,
        upload=file,
        version_status=version_status,
        note=note,
        actor=current_user,
        storage=storage,
    )
    return ContractVersionOut.model_validate(version)


@router.get("/{version_id}/file")
def download_contract_version_file(
    contract_id: uuid.UUID,
    version_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: LocalFileStorage = Depends(get_storage),
) -> FileResponse:
    """Stream a version document (inline for PDF, attachment for DOCX) and record audit event."""
    version, file_path = version_service.open_version_file(
        db,
        contract_id=contract_id,
        version_id=version_id,
        viewer=current_user,
        storage=storage,
    )
    disposition = "inline" if version.mime_type == PDF_MIME else "attachment"
    return FileResponse(
        path=file_path,
        media_type=version.mime_type,
        filename=version.file_name,
        content_disposition_type=disposition,
    )

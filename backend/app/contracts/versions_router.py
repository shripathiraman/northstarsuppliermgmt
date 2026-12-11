"""Contract document version routes (upload, history, view source)."""

import uuid

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    Header,
    Response,
    UploadFile,
    status,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, require_role
from app.contracts import version_service
from app.contracts.dependencies import valid_visible_contract
from app.contracts.models import Contract
from app.contracts.schemas import ContractVersionOut
from app.contracts.version_service import PDF_MIME, get_storage
from app.core.concurrency import (
    compute_request_hash,
    format_etag,
    parse_if_match,
    run_idempotent,
)
from app.core.database import get_db
from app.core.enums import DocumentSourceKind, UserRole, VersionStatus
from app.core.storage import PostgresDocumentStorage
from app.documents.extraction import Extractor, get_extractor, run_extraction_background
from app.users.models import User

router = APIRouter(prefix="/contracts/{contract_id}/versions", tags=["Versions", "Workspace"])
WRITE_ROLES = require_role(UserRole.PROCUREMENT, UserRole.ADMIN)


@router.get("", response_model=list[ContractVersionOut])
async def list_contract_versions(
    contract: Contract = Depends(valid_visible_contract),
    db: AsyncSession = Depends(get_db),
) -> list[ContractVersionOut]:
    """List document versions for a visible contract, newest first."""
    versions = await version_service.list_versions(db, contract.id)
    return [ContractVersionOut.model_validate(v) for v in versions]


@router.post("", response_model=ContractVersionOut, status_code=status.HTTP_201_CREATED)
async def upload_contract_version(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    version_status: VersionStatus = Form(default=VersionStatus.DRAFT),
    is_signed: bool = Form(default=False),
    note: str | None = Form(default=None, max_length=500),
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(WRITE_ROLES),
    contract: Contract = Depends(valid_visible_contract),
    db: AsyncSession = Depends(get_db),
    storage: PostgresDocumentStorage = Depends(get_storage),
    extractor: Extractor = Depends(get_extractor),
):
    """Upload a PDF/DOCX document version (PROCUREMENT, ADMIN)."""
    expected_version = parse_if_match(if_match)
    if version_status != VersionStatus.DRAFT:
        # Preserve existing 422 VERSION_APPROVAL_REQUIRES_REVIEW check before reading upload
        await version_service.upload_version(
            db,
            contract_id=contract.id,
            upload=file,
            version_status=version_status,
            is_signed=is_signed,
            note=note,
            actor=current_user,
            storage=storage,
            expected_version=expected_version,
        )

    pre_read = await version_service.validate_and_read_upload(file)
    safe_name, _, _, digest = pre_read
    created_version_id: list[uuid.UUID] = []

    async def _exec():
        version = await version_service.upload_version(
            db,
            contract_id=contract.id,
            version_status=version_status,
            is_signed=is_signed,
            note=note,
            actor=current_user,
            storage=storage,
            expected_version=expected_version,
            commit=False,
            pre_read=pre_read,
        )
        created_version_id.append(version.id)
        contract_ver = await db.scalar(select(Contract.version).where(Contract.id == contract.id))
        headers = {"ETag": format_etag(int(contract_ver))} if contract_ver is not None else None
        return ContractVersionOut.model_validate(version), headers

    response = await run_idempotent(
        db,
        actor=current_user,
        method="POST",
        path=f"/api/v1/contracts/{contract.id}/versions",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(
            {
                "if_match": expected_version,
                "version_status": version_status.value,
                "is_signed": is_signed,
                "note": note,
                "file_name": safe_name,
                "sha256": digest,
            }
        ),
        status_code=status.HTTP_201_CREATED,
        execute=_exec,
    )
    if created_version_id:
        background_tasks.add_task(
            run_extraction_background,
            db,
            source_kind=DocumentSourceKind.CONTRACT_VERSION,
            version_id=created_version_id[0],
            actor_user_id=current_user.id,
            extractor=extractor,
        )
    return response


@router.get("/{version_id}/file")
async def download_contract_version_file(
    version_id: uuid.UUID,
    contract: Contract = Depends(valid_visible_contract),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    storage: PostgresDocumentStorage = Depends(get_storage),
) -> Response:
    """Stream a version document from PostgreSQL (inline for PDF, attachment for DOCX)."""
    version, content = await version_service.open_version_file(
        db,
        contract_id=contract.id,
        version_id=version_id,
        viewer=current_user,
        storage=storage,
    )
    disposition = "inline" if version.mime_type == PDF_MIME else "attachment"
    safe_filename = version.file_name.replace('"', "")
    return Response(
        content=content,
        media_type=version.mime_type,
        headers={
            "Content-Disposition": f'{disposition}; filename="{safe_filename}"',
        },
    )

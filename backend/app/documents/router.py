"""FastAPI routes for managed documents (CC-08)."""

import uuid
from datetime import date

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    Header,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.contracts.version_service import validate_and_read_upload
from app.core.concurrency import (
    compute_request_hash,
    format_etag,
    parse_if_match,
    run_idempotent,
)
from app.core.database import get_db
from app.core.enums import DocumentOwnerType, DocumentSourceKind, DocumentType
from app.core.schemas import PaginatedResponse
from app.documents import service
from app.documents.dependencies import valid_visible_document
from app.documents.extraction import Extractor, get_extractor, run_extraction_background
from app.documents.models import Document
from app.documents.schemas import (
    DocumentArchiveRequest,
    DocumentDetailOut,
    DocumentListItemOut,
    DocumentSearchHitOut,
    DocumentUpdate,
    DocumentVersionOut,
)
from app.users.models import User

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.get("", response_model=PaginatedResponse[DocumentListItemOut])
async def list_documents(
    owner_type: DocumentOwnerType | None = Query(default=None),
    doc_type: list[DocumentType] | None = Query(default=None),
    contract_id: uuid.UUID | None = Query(default=None),
    supplier_id: uuid.UUID | None = Query(default=None),
    expiring_within_days: int | None = Query(default=None, ge=0, le=3650),
    include_archived: bool = Query(default=False),
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[DocumentListItemOut]:
    """List visible documents with owner, type, expiry, archive, and text filters."""
    items, total = await service.list_documents(
        db,
        current_user,
        owner_type=owner_type,
        doc_types=doc_type,
        contract_id=contract_id,
        supplier_id=supplier_id,
        expiring_within_days=expiring_within_days,
        include_archived=include_archived,
        q=q,
        page=page,
        size=size,
    )
    return PaginatedResponse[DocumentListItemOut](
        items=items,
        page=page,
        size=size,
        total=total,
    )


@router.post("", response_model=DocumentDetailOut, status_code=status.HTTP_201_CREATED)
async def create_document(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    owner_type: DocumentOwnerType = Form(...),
    doc_type: DocumentType = Form(...),
    title: str = Form(..., min_length=1, max_length=200),
    contract_id: uuid.UUID | None = Form(default=None),
    supplier_id: uuid.UUID | None = Form(default=None),
    description: str | None = Form(default=None, max_length=500),
    expiry_date: date | None = Form(default=None),
    note: str | None = Form(default=None, max_length=500),
    acknowledge_duplicate: bool = Form(default=False),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    extractor: Extractor = Depends(get_extractor),
):
    """Upload a new managed document (v1) and trigger background text extraction."""
    pre_read = await validate_and_read_upload(file)
    safe_name, _, _, digest = pre_read
    created_version_id: list[uuid.UUID] = []

    async def _exec():
        doc = await service.create_document(
            db,
            actor=current_user,
            owner_type=owner_type,
            contract_id=contract_id,
            supplier_id=supplier_id,
            doc_type=doc_type,
            title=title,
            description=description,
            expiry_date=expiry_date,
            note=note,
            acknowledge_duplicate=acknowledge_duplicate,
            pre_read=pre_read,
            method=request.method,
            path=request.url.path,
        )
        if doc.versions:
            created_version_id.append(doc.versions[0].id)
        detail = await service.to_detail(db, doc)
        return detail, {"ETag": format_etag(doc.version)}

    response = await run_idempotent(
        db,
        actor=current_user,
        method="POST",
        path="/api/v1/documents",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(
            {
                "owner_type": owner_type.value,
                "contract_id": str(contract_id) if contract_id else None,
                "supplier_id": str(supplier_id) if supplier_id else None,
                "doc_type": doc_type.value,
                "title": title,
                "description": description,
                "expiry_date": expiry_date.isoformat() if expiry_date else None,
                "note": note,
                "acknowledge_duplicate": acknowledge_duplicate,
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
            source_kind=DocumentSourceKind.DOCUMENT_VERSION,
            version_id=created_version_id[0],
            actor_user_id=current_user.id,
            extractor=extractor,
        )
    return response


@router.get("/search", response_model=list[DocumentSearchHitOut])
async def search_documents(
    q: str = Query(..., min_length=3, max_length=200),
    limit: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DocumentSearchHitOut]:
    """Keyword search inside extracted text of visible current documents and agreements."""
    return await service.search_documents(db, user=current_user, query=q, limit=limit)


@router.get("/{document_id}", response_model=DocumentDetailOut)
async def get_document(
    response: Response,
    doc: Document = Depends(valid_visible_document),
    db: AsyncSession = Depends(get_db),
) -> DocumentDetailOut:
    """Return document metadata, version history, and audit trail."""
    response.headers["ETag"] = format_etag(doc.version)
    return await service.to_detail(db, doc)


@router.patch("/{document_id}", response_model=DocumentDetailOut)
async def update_document(
    request: Request,
    payload: DocumentUpdate,
    response: Response,
    if_match: str | None = Header(default=None, alias="If-Match"),
    doc: Document = Depends(valid_visible_document),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentDetailOut:
    """Update document title, description, or expiry date (If-Match required)."""
    expected_version = parse_if_match(if_match)
    updated = await service.update_document(
        db,
        doc=doc,
        payload=payload,
        actor=current_user,
        expected_version=expected_version,
        method=request.method,
        path=request.url.path,
    )
    response.headers["ETag"] = format_etag(updated.version)
    return await service.to_detail(db, updated)


@router.post(
    "/{document_id}/versions",
    response_model=DocumentVersionOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document_version(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    note: str | None = Form(default=None, max_length=500),
    acknowledge_duplicate: bool = Form(default=False),
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    doc: Document = Depends(valid_visible_document),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    extractor: Extractor = Depends(get_extractor),
):
    """Upload a new version of an existing document and supersede the previous version."""
    expected_version = parse_if_match(if_match)
    pre_read = await validate_and_read_upload(file)
    safe_name, _, _, digest = pre_read
    created_version_id: list[uuid.UUID] = []

    async def _exec():
        updated_doc, new_ver = await service.upload_document_version(
            db,
            doc=doc,
            actor=current_user,
            expected_version=expected_version,
            note=note,
            acknowledge_duplicate=acknowledge_duplicate,
            pre_read=pre_read,
            method=request.method,
            path=request.url.path,
        )
        created_version_id.append(new_ver.id)
        return DocumentVersionOut.model_validate(new_ver), {
            "ETag": format_etag(updated_doc.version)
        }

    response = await run_idempotent(
        db,
        actor=current_user,
        method="POST",
        path=f"/api/v1/documents/{doc.id}/versions",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(
            {
                "if_match": expected_version,
                "note": note,
                "acknowledge_duplicate": acknowledge_duplicate,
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
            source_kind=DocumentSourceKind.DOCUMENT_VERSION,
            version_id=created_version_id[0],
            actor_user_id=current_user.id,
            extractor=extractor,
        )
    return response


@router.post("/{document_id}/archive", response_model=DocumentDetailOut)
async def archive_document(
    request: Request,
    payload: DocumentArchiveRequest,
    response: Response,
    if_match: str | None = Header(default=None, alias="If-Match"),
    doc: Document = Depends(valid_visible_document),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentDetailOut:
    """Archive a document (PROCUREMENT/ADMIN only, reason and If-Match required)."""
    expected_version = parse_if_match(if_match)
    archived = await service.archive_document(
        db,
        doc=doc,
        reason=payload.reason,
        actor=current_user,
        expected_version=expected_version,
        method=request.method,
        path=request.url.path,
    )
    response.headers["ETag"] = format_etag(archived.version)
    return await service.to_detail(db, archived)


@router.get("/{document_id}/versions/{version_id}/file")
async def download_document_version_file(
    version_id: uuid.UUID,
    doc: Document = Depends(valid_visible_document),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Stream file bytes for a document version and record DOCUMENT_VIEWED audit."""
    version, content, disposition = await service.open_document_version_file(
        db, doc=doc, version_id=version_id, actor=current_user
    )
    return Response(
        content=content,
        media_type=version.mime_type,
        headers={
            "Content-Disposition": f'{disposition}; filename="{version.file_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )

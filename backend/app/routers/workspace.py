import logging
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import FileResponse

from backend.app.auth.dependencies import get_current_user, require_role
from backend.app.config import settings
from backend.app.database import get_db_session, require_database_tables
from backend.app.errors import ApiError
from backend.app.models.approval import ContractApproval
from backend.app.models.audit_event import AuditEvent
from backend.app.models.contract import Contract
from backend.app.models.supplier import Supplier
from backend.app.models.user import User
from backend.app.models.version import ContractVersion
from backend.app.schemas.auth import UserRole, UserSummaryResponse
from backend.app.schemas.supplier import SupplierResponse
from backend.app.schemas.workspace import (
    ActivityEventResponse,
    ApprovalListRequest,
    ApprovalResponse,
    ContractBucketFilter,
    ContractDetailResponse,
    ContractListItemResponse,
    ContractListResponse,
    ContractVersionResponse,
    NextActionResponse,
    WorkspaceSummaryResponse,
)
from backend.app.services.bucket_service import (
    bucket_expression,
    business_today,
    calculate_bucket,
    days_to_notice_expression,
    is_expired_expression,
)
from backend.app.services.document_storage import LocalDocumentStorage
from backend.app.services.workspace_service import (
    awaiting_me_expression,
    bucket_filter_expression,
    current_contract_version,
    visible_contracts_expression,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Workspace", "Approvers"])
_WRITE_ROLES = (UserRole.PROCUREMENT, UserRole.ADMIN)
_ACTIVITY_LABELS = {
    "CONTRACT_CREATED": "Contract created",
    "CONTRACT_UPDATED": "Contract updated",
    "APPROVERS_ASSIGNED": "Approvers assigned",
    "VERSION_UPLOADED": "Version uploaded",
    "DOCUMENT_VIEWED": "Document viewed",
}


def _validated_search(query: str | None) -> str | None:
    if query is None:
        return None
    normalized = query.strip()
    if len(normalized) < 2:
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            "Search terms must contain at least 2 characters.",
        )
    escaped = normalized.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


async def _get_visible_contract(
    session: AsyncSession,
    contract_id: UUID,
    user: User,
) -> Contract:
    contract = await session.scalar(
        select(Contract).where(
            Contract.id == contract_id,
            visible_contracts_expression(user),
        )
    )
    if contract is None:
        raise ApiError(404, "CONTRACT_NOT_FOUND", "Contract was not found.")
    return contract


async def _version_response(
    session: AsyncSession,
    version: ContractVersion,
) -> ContractVersionResponse:
    uploader = await session.get(User, version.uploaded_by)
    if uploader is None:
        raise RuntimeError(f"Uploader {version.uploaded_by} for a version is missing")
    return ContractVersionResponse(
        id=version.id,
        version_no=version.version_no,
        version_status=version.version_status,
        file_name=version.file_name,
        mime_type=version.mime_type,
        size_bytes=version.size_bytes,
        sha256=version.sha256,
        uploaded_by=UserSummaryResponse.model_validate(uploader),
        uploaded_at=version.uploaded_at,
    )


async def _require_version_tables(
    session: AsyncSession,
    *table_names: str,
) -> None:
    if settings.visibility_mode == "SCOPED":
        table_names = ("contract_approvals", *table_names)
    await require_database_tables(session, *table_names)


@router.get(
    "/workspace/summary",
    response_model=WorkspaceSummaryResponse,
)
async def workspace_summary(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    user: Annotated[User, Depends(get_current_user)],
) -> WorkspaceSummaryResponse:
    await require_database_tables(session, "contract_approvals")
    as_of = business_today()
    bucket = bucket_expression(as_of)
    awaiting = awaiting_me_expression(user.id)
    visible = visible_contracts_expression(user)
    counts = await session.execute(
        select(
            func.count().filter(bucket == "DUE_SOON"),
            func.count().filter(awaiting),
            func.count().filter(bucket == "AT_RISK"),
        )
        .select_from(Contract)
        .where(visible)
    ).one()
    return WorkspaceSummaryResponse(
        as_of=as_of,
        due_soon=counts[0],
        awaiting_me=counts[1],
        at_risk=counts[2],
    )


@router.get("/contracts", response_model=ContractListResponse)
async def list_workspace_contracts(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    user: Annotated[User, Depends(get_current_user)],
    q: str | None = Query(default=None, min_length=2, max_length=100),
    bucket: ContractBucketFilter | None = None,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=25, ge=1, le=100),
) -> ContractListResponse:
    await require_database_tables(session, "contract_approvals")
    as_of = business_today()
    search = _validated_search(q)
    filters = [visible_contracts_expression(user)]
    if search is not None:
        filters.append(
            or_(
                Contract.contract_ref.ilike(search, escape="\\"),
                Contract.title.ilike(search, escape="\\"),
                Supplier.name.ilike(search, escape="\\"),
            )
        )
    if bucket is not None:
        filters.append(bucket_filter_expression(bucket, user.id, as_of))

    total = (
        await session.scalar(
            select(func.count())
            .select_from(Contract)
            .join(Supplier, Supplier.id == Contract.supplier_id)
            .where(*filters)
        )
        or 0
    )
    bucket_value = bucket_expression(as_of).label("bucket")
    awaiting_value = awaiting_me_expression(user.id).label("awaiting_me")
    days_value = days_to_notice_expression(as_of).label("days_to_notice")
    expired_value = is_expired_expression(as_of)
    rows = await session.execute(
        select(
            Contract,
            Supplier.name,
            bucket_value,
            awaiting_value,
            days_value,
        )
        .join(Supplier, Supplier.id == Contract.supplier_id)
        .where(*filters)
        .order_by(
            expired_value.asc(),
            Contract.notice_deadline.asc(),
            Contract.id.asc(),
        )
        .offset((page - 1) * size)
        .limit(size)
    )
    rows = rows.all()
    items = [
        ContractListItemResponse(
            id=contract.id,
            contract_ref=contract.contract_ref,
            title=contract.title,
            supplier_name=supplier_name,
            notice_deadline=contract.notice_deadline,
            days_to_notice=days_to_notice,
            bucket=bucket_name,
            awaiting_me=awaiting_me,
            status=contract.status,
        )
        for contract, supplier_name, bucket_name, awaiting_me, days_to_notice in rows
    ]
    return ContractListResponse(items=items, page=page, size=size, total=total)


@router.get("/contracts/{contract_id}", response_model=ContractDetailResponse)
async def get_contract_detail(
    contract_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    user: Annotated[User, Depends(get_current_user)],
) -> ContractDetailResponse:
    await require_database_tables(session, "contract_approvals", "contract_versions")
    contract = await _get_visible_contract(session, contract_id, user)
    supplier = await session.get(Supplier, contract.supplier_id)
    owner = await session.get(User, contract.owner_user_id)
    if supplier is None or owner is None:
        raise RuntimeError(f"Contract {contract_id} has a missing supplier or owner")

    approver_rows = await session.scalars(
        select(ContractApproval)
        .where(ContractApproval.contract_id == contract.id)
        .order_by(ContractApproval.sequence, ContractApproval.id)
    )
    approvals = []
    for approval in approver_rows.all():
        approver = await session.get(User, approval.approver_user_id)
        if approver is None:
            raise RuntimeError(
                f"Approver {approval.approver_user_id} for contract {contract.id} is missing"
            )
        approvals.append(
            ApprovalResponse(
                id=approval.id,
                approver_user_id=approval.approver_user_id,
                approver_role=approval.approver_role,
                sequence=approval.sequence,
                status=approval.status,
                due_date=approval.due_date,
                approver=UserSummaryResponse.model_validate(approver),
            )
        )

    version = await current_contract_version(session, contract.id)
    current_version = await _version_response(session, version) if version is not None else None
    next_action_owner = (
        await session.get(User, contract.next_action_owner_id)
        if contract.next_action_owner_id is not None
        else None
    )
    next_action = None
    if (
        contract.next_action_text is not None
        or next_action_owner is not None
        or contract.next_action_due is not None
    ):
        next_action = NextActionResponse(
            text=contract.next_action_text,
            owner=(
                UserSummaryResponse.model_validate(next_action_owner)
                if next_action_owner is not None
                else None
            ),
            due_date=contract.next_action_due,
        )

    as_of = business_today()
    return ContractDetailResponse(
        id=contract.id,
        contract_ref=contract.contract_ref,
        title=contract.title,
        supplier_name=supplier.name,
        notice_deadline=contract.notice_deadline,
        days_to_notice=(contract.notice_deadline - as_of).days,
        bucket=calculate_bucket(contract, as_of),
        awaiting_me=bool(
            await session.scalar(
                select(awaiting_me_expression(user.id)).where(Contract.id == contract.id)
            )
        ),
        status=contract.status,
        supplier=SupplierResponse.model_validate(supplier),
        owner=UserSummaryResponse.model_validate(owner),
        contract_type=contract.contract_type,
        start_date=contract.start_date,
        expiry_date=contract.expiry_date,
        notice_period_days=contract.notice_period_days,
        is_expired=(contract.status == "TERMINATED" or contract.expiry_date < as_of),
        value=contract.value,
        currency=contract.currency,
        next_action=next_action,
        current_version=current_version,
        current_version_is_approved=(version is not None and version.version_status == "APPROVED"),
        approvals=approvals,
    )


@router.get(
    "/contracts/{contract_id}/activity",
    response_model=list[ActivityEventResponse],
)
async def contract_activity(
    contract_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    user: Annotated[User, Depends(get_current_user)],
    limit: int = Query(default=10, ge=1, le=100),
) -> list[ActivityEventResponse]:
    await require_database_tables(session, "contract_approvals", "audit_events")
    await _get_visible_contract(session, contract_id, user)
    events = await session.execute(
        select(AuditEvent, User)
        .join(User, User.id == AuditEvent.actor_user_id)
        .where(AuditEvent.contract_id == contract_id)
        .order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc())
        .limit(limit)
    )
    return [
        ActivityEventResponse(
            id=event.id,
            action=event.action,
            label=(
                event.details.get("label")
                if event.details and event.details.get("label")
                else _ACTIVITY_LABELS.get(
                    event.action,
                    event.action.replace("_", " ").title(),
                )
            ),
            actor=UserSummaryResponse.model_validate(actor),
            occurred_at=event.occurred_at,
        )
        for event, actor in events.all()
    ]


@router.get(
    "/contracts/{contract_id}/versions",
    response_model=list[ContractVersionResponse],
    tags=["Versions"],
)
async def contract_versions(
    contract_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    user: Annotated[User, Depends(get_current_user)],
) -> list[ContractVersionResponse]:
    await _require_version_tables(session, "contract_versions")
    await _get_visible_contract(session, contract_id, user)
    versions = await session.scalars(
        select(ContractVersion)
        .where(ContractVersion.contract_id == contract_id)
        .order_by(ContractVersion.version_no.desc())
    )
    return [await _version_response(session, version) for version in versions.all()]


@router.post(
    "/contracts/{contract_id}/versions",
    response_model=ContractVersionResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Versions"],
    dependencies=[Depends(require_role(*_WRITE_ROLES))],
)
async def upload_contract_version(
    contract_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    user: Annotated[User, Depends(get_current_user)],
    file: Annotated[UploadFile, File()],
    version_status: Annotated[Literal["DRAFT", "APPROVED"], Form()],
    note: Annotated[str | None, Form(max_length=500)] = None,
) -> ContractVersionResponse:
    await _require_version_tables(session, "contract_versions", "audit_events")
    await _get_visible_contract(session, contract_id, user)

    storage = LocalDocumentStorage(settings.document_storage_path)
    staged = None
    storage_key: str | None = None
    published = False
    committed = False
    try:
        staged = await storage.stage(file)
        contract = await session.scalar(
            select(Contract)
            .where(
                Contract.id == contract_id,
                visible_contracts_expression(user),
            )
            .with_for_update()
        )
        if contract is None:
            raise ApiError(404, "CONTRACT_NOT_FOUND", "Contract was not found.")

        current_max = await session.scalar(
            select(func.coalesce(func.max(ContractVersion.version_no), 0)).where(
                ContractVersion.contract_id == contract_id
            )
        )
        version_id = uuid4()
        version_no = current_max + 1
        storage_key = f"{contract_id}/{version_id}{staged.extension}"
        version = ContractVersion(
            id=version_id,
            contract_id=contract_id,
            version_no=version_no,
            version_status=version_status,
            file_name=staged.file_name,
            mime_type=staged.mime_type,
            size_bytes=staged.size_bytes,
            sha256=staged.sha256,
            storage_key=storage_key,
            uploaded_by=user.id,
        )

        storage.publish(staged.path, storage_key)
        published = True
        if version_status == "APPROVED":
            await session.execute(
                update(ContractVersion)
                .where(
                    ContractVersion.contract_id == contract_id,
                    ContractVersion.version_status == "APPROVED",
                )
                .values(version_status="SUPERSEDED")
            )
        session.add(version)
        details = {
            "version_no": version_no,
            "version_status": version_status,
            "file_name": staged.file_name,
            "sha256": staged.sha256,
        }
        if note:
            details["note"] = note
        session.add(
            AuditEvent(
                entity_type="CONTRACT_VERSION",
                entity_id=version.id,
                contract_id=contract_id,
                action="VERSION_UPLOADED",
                actor_user_id=user.id,
                details=details,
            )
        )
        await session.commit()
        committed = True
        await session.refresh(version)
    except OSError as error:
        await session.rollback()
        if published and not committed and storage_key is not None:
            storage.remove(storage_key)
        raise ApiError(
            503,
            "STORAGE_UNAVAILABLE",
            "Document storage is unavailable.",
        ) from error
    except Exception:
        await session.rollback()
        if published and not committed and storage_key is not None:
            storage.remove(storage_key)
        raise
    finally:
        if staged is not None:
            storage.discard(staged.path)
        await file.close()

    return await _version_response(session, version)


@router.get(
    "/contracts/{contract_id}/versions/{version_id}/file",
    response_class=FileResponse,
    tags=["Versions"],
)
async def stream_contract_version(
    contract_id: UUID,
    version_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    user: Annotated[User, Depends(get_current_user)],
) -> FileResponse:
    await _require_version_tables(session, "contract_versions", "audit_events")
    await _get_visible_contract(session, contract_id, user)
    version = await session.scalar(
        select(ContractVersion).where(
            ContractVersion.id == version_id,
            ContractVersion.contract_id == contract_id,
        )
    )
    if version is None:
        raise ApiError(404, "VERSION_NOT_FOUND", "Version was not found.")

    storage = LocalDocumentStorage(settings.document_storage_path)
    try:
        file_path = storage.resolve_key(version.storage_key)
    except ValueError:
        logger.exception("Invalid storage key for contract version %s", version_id)
        raise ApiError(
            404,
            "FILE_NOT_FOUND",
            "Document unavailable - contact Procurement.",
        ) from None
    if not file_path.is_file():
        logger.error(
            "Document file is missing for contract version %s",
            version_id,
        )
        raise ApiError(
            404,
            "FILE_NOT_FOUND",
            "Document unavailable - contact Procurement.",
        )

    session.add(
        AuditEvent(
            entity_type="CONTRACT_VERSION",
            entity_id=version.id,
            contract_id=contract_id,
            action="DOCUMENT_VIEWED",
            actor_user_id=user.id,
            details={"version_no": version.version_no},
        )
    )
    await session.commit()
    return FileResponse(
        file_path,
        media_type=version.mime_type,
        filename=version.file_name,
        content_disposition_type=(
            "inline" if version.mime_type == "application/pdf" else "attachment"
        ),
    )


@router.get(
    "/contracts/{contract_id}/approvers",
    response_model=list[ApprovalResponse],
)
async def list_contract_approvers(
    contract_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    user: Annotated[User, Depends(get_current_user)],
) -> list[ApprovalResponse]:
    await require_database_tables(session, "contract_approvals")
    await _get_visible_contract(session, contract_id, user)
    approvals = await session.scalars(
        select(ContractApproval)
        .where(ContractApproval.contract_id == contract_id)
        .order_by(ContractApproval.sequence, ContractApproval.id)
    )
    result = []
    for approval in approvals.all():
        approver = await session.get(User, approval.approver_user_id)
        if approver is None:
            raise RuntimeError(
                f"Approver {approval.approver_user_id} for contract {contract_id} is missing"
            )
        result.append(
            ApprovalResponse(
                id=approval.id,
                approver_user_id=approval.approver_user_id,
                approver_role=approval.approver_role,
                sequence=approval.sequence,
                status=approval.status,
                due_date=approval.due_date,
                approver=UserSummaryResponse.model_validate(approver),
            )
        )
    return result


@router.put(
    "/contracts/{contract_id}/approvers",
    response_model=list[ApprovalResponse],
    dependencies=[Depends(require_role(*_WRITE_ROLES))],
)
async def replace_contract_approvers(
    contract_id: UUID,
    request: ApprovalListRequest,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    user: Annotated[User, Depends(get_current_user)],
) -> list[ApprovalResponse]:
    await require_database_tables(session, "contract_approvals")
    contract = await _get_visible_contract(session, contract_id, user)
    user_ids = [item.approver_user_id for item in request.approvers]
    if len(user_ids) != len(set(user_ids)):
        raise ApiError(
            422,
            "DUPLICATE_APPROVER",
            "A user cannot be assigned as an approver more than once.",
        )
    if contract.owner_user_id in user_ids:
        raise ApiError(
            422,
            "SELF_APPROVAL_NOT_ALLOWED",
            "The contract owner cannot be assigned as an approver.",
        )

    active_user_ids = (
        set(
            (
                await session.scalars(
                    select(User.id).where(
                        User.id.in_(user_ids),
                        User.active.is_(True),
                    )
                )
            ).all()
        )
        if user_ids
        else set()
    )
    if active_user_ids != set(user_ids):
        raise ApiError(
            422,
            "USER_NOT_FOUND",
            "One or more approver users do not exist or are inactive.",
        )

    await session.execute(
        delete(ContractApproval).where(ContractApproval.contract_id == contract_id)
    )
    new_approvals = [
        ContractApproval(
            contract_id=contract_id,
            approver_user_id=item.approver_user_id,
            approver_role=item.approver_role,
            sequence=item.sequence if item.sequence is not None else index,
            status=item.status,
            due_date=item.due_date,
        )
        for index, item in enumerate(request.approvers, start=1)
    ]
    session.add_all(new_approvals)
    await session.commit()

    result = []
    for approval in (
        await session.scalars(
            select(ContractApproval)
            .where(ContractApproval.contract_id == contract_id)
            .order_by(ContractApproval.sequence, ContractApproval.id)
        )
    ).all():
        approver = await session.get(User, approval.approver_user_id)
        if approver is None:
            raise RuntimeError(
                f"Approver {approval.approver_user_id} for contract {contract_id} is missing"
            )
        result.append(
            ApprovalResponse(
                id=approval.id,
                approver_user_id=approval.approver_user_id,
                approver_role=approval.approver_role,
                sequence=approval.sequence,
                status=approval.status,
                due_date=approval.due_date,
                approver=UserSummaryResponse.model_validate(approver),
            )
        )
    return result

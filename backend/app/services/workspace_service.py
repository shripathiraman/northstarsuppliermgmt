from datetime import date
from uuid import UUID

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import ColumnElement

from backend.app.auth.visibility import visible_contracts
from backend.app.models.approval import ContractApproval
from backend.app.models.contract import Contract
from backend.app.models.user import User
from backend.app.models.version import ContractVersion
from backend.app.schemas.workspace import ContractBucketFilter
from backend.app.services.bucket_service import bucket_expression


def awaiting_me_expression(user_id: UUID) -> ColumnElement[bool]:
    return exists(
        select(1).where(
            ContractApproval.contract_id == Contract.id,
            ContractApproval.approver_user_id == user_id,
            ContractApproval.status.in_(("PENDING", "IN_REVIEW")),
        )
    )


def visible_contracts_expression(user: User) -> ColumnElement[bool]:
    return visible_contracts(user, Contract.__table__)


async def current_contract_version(
    session: AsyncSession,
    contract_id: UUID,
) -> ContractVersion | None:
    approved = await session.scalar(
        select(ContractVersion)
        .where(
            ContractVersion.contract_id == contract_id,
            ContractVersion.version_status == "APPROVED",
        )
        .order_by(ContractVersion.version_no.desc())
        .limit(1)
    )
    if approved is not None:
        return approved
    return await session.scalar(
        select(ContractVersion)
        .where(
            ContractVersion.contract_id == contract_id,
            ContractVersion.version_status == "DRAFT",
        )
        .order_by(ContractVersion.version_no.desc())
        .limit(1)
    )


def bucket_filter_expression(
    bucket: ContractBucketFilter,
    user_id: UUID,
    as_of: date,
) -> ColumnElement[bool]:
    if bucket == ContractBucketFilter.AWAITING_ME:
        return awaiting_me_expression(user_id)
    return bucket_expression(as_of) == bucket.value

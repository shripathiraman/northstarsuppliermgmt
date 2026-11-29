from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import Field

from backend.app.schemas.auth import UserRole, UserSummaryResponse
from backend.app.schemas.common import PageResponse, RequestModel
from backend.app.schemas.contract import ContractStatus, ContractType
from backend.app.schemas.supplier import SupplierResponse


class ContractBucket(StrEnum):
    DUE_SOON = "DUE_SOON"
    AT_RISK = "AT_RISK"
    EXPIRED = "EXPIRED"


class ContractBucketFilter(StrEnum):
    DUE_SOON = "DUE_SOON"
    AWAITING_ME = "AWAITING_ME"
    AT_RISK = "AT_RISK"


class WorkspaceSummaryResponse(RequestModel):
    as_of: date
    due_soon: int = Field(ge=0)
    awaiting_me: int = Field(ge=0)
    at_risk: int = Field(ge=0)


class ContractListItemResponse(RequestModel):
    id: UUID
    contract_ref: str
    title: str
    supplier_name: str
    notice_deadline: date
    days_to_notice: int
    bucket: ContractBucket | None
    awaiting_me: bool
    status: ContractStatus


class ContractListResponse(PageResponse[ContractListItemResponse]):
    pass


class ContractVersionResponse(RequestModel):
    id: UUID
    version_no: int
    version_status: Literal["DRAFT", "APPROVED", "SUPERSEDED"]
    file_name: str
    mime_type: str
    size_bytes: int
    sha256: str
    uploaded_by: UserSummaryResponse
    uploaded_at: datetime


class ApprovalInput(RequestModel):
    approver_user_id: UUID
    approver_role: Literal["PROCUREMENT", "LEGAL", "FINANCE", "SECURITY"]
    sequence: int | None = Field(default=None, ge=1)
    status: Literal["PENDING", "IN_REVIEW", "DONE", "RETURNED"]
    due_date: date | None = None


class ApprovalListRequest(RequestModel):
    approvers: list[ApprovalInput]


class ApprovalResponse(RequestModel):
    id: UUID
    approver_user_id: UUID
    approver_role: UserRole
    sequence: int
    status: Literal["PENDING", "IN_REVIEW", "DONE", "RETURNED"]
    due_date: date | None
    approver: UserSummaryResponse


class NextActionResponse(RequestModel):
    text: str | None
    owner: UserSummaryResponse | None
    due_date: date | None


class ContractDetailResponse(ContractListItemResponse):
    supplier: SupplierResponse
    owner: UserSummaryResponse
    contract_type: ContractType
    start_date: date
    expiry_date: date
    notice_period_days: int
    is_expired: bool
    value: Decimal | None
    currency: str | None
    next_action: NextActionResponse | None
    current_version: ContractVersionResponse | None
    current_version_is_approved: bool
    approvals: list[ApprovalResponse]


class ActivityEventResponse(RequestModel):
    id: UUID
    action: str
    label: str
    actor: UserSummaryResponse
    occurred_at: datetime

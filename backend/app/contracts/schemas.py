"""Contract, workspace, version, approval, and activity schemas."""

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import ConfigDict, Field, field_validator, model_validator

from app.auth.schemas import UserSummary
from app.core.currencies import validate_iso4217_currency
from app.core.enums import (
    ContractCategory,
    ContractStatus,
    ContractType,
    ExtractionStatus,
    VersionStatus,
)
from app.core.schemas import OrmSchema, StrictSchema
from app.reviews.schemas import ReviewCycleOut
from app.suppliers.schemas import SupplierOut

# Optional SharePoint (or other) location of the source document: https only, no spaces.
SOURCE_REFERENCE_PATTERN = r"^https://\S+$"

BucketType = Literal["DUE_SOON", "AT_RISK", "EXPIRED"] | None
BucketFilter = Literal["DUE_SOON", "AWAITING_ME", "AT_RISK"]


class WorkspaceSummaryOut(OrmSchema):
    as_of: date
    due_soon: int
    awaiting_me: int
    at_risk: int


class ContractListItemOut(OrmSchema):
    id: uuid.UUID
    contract_ref: str
    title: str
    supplier_name: str
    notice_deadline: date
    days_to_notice: int
    bucket: BucketType = None
    awaiting_me: bool
    status: ContractStatus
    confidential: bool = False
    setup_incomplete: bool = False


class DuplicateCandidateOut(OrmSchema):
    id: uuid.UUID
    contract_ref: str
    title: str
    contract_type: ContractType
    status: ContractStatus
    expiry_date: date


class NextActionOut(OrmSchema):
    text: str
    owner: UserSummary | None = None
    due_date: date | None = None


class ContractVersionOut(OrmSchema):
    id: uuid.UUID
    version_no: int
    version_status: VersionStatus
    is_signed: bool = False
    file_name: str
    mime_type: str
    size_bytes: int
    sha256: str
    note: str | None = None
    uploaded_by: UserSummary = Field(validation_alias="uploader")
    uploaded_at: datetime
    extraction_status: ExtractionStatus = ExtractionStatus.PENDING
    extraction_error: str | None = None


class ContractDetailOut(ContractListItemOut):
    supplier: SupplierOut
    owner: UserSummary
    contract_type: ContractType
    start_date: date
    effective_date: date | None = None
    expiry_date: date
    notice_period_days: int
    is_expired: bool
    value: float | None = None
    currency: str | None = None
    uplift: str | None = None
    auto_renewal: bool = False
    next_action: NextActionOut | None = None
    current_version: ContractVersionOut | None = None
    latest_version: ContractVersionOut | None = None
    current_version_is_approved: bool
    has_signed_copy: bool = False
    signed_version: ContractVersionOut | None = None
    current_cycle: ReviewCycleOut | None = None
    review_cycles: list[ReviewCycleOut] = Field(default_factory=list)
    category: ContractCategory | None = None
    source_reference: str | None = None
    version: int = 1


class ContractCreate(StrictSchema):
    title: str = Field(min_length=3, max_length=200)
    supplier_id: uuid.UUID
    owner_user_id: uuid.UUID
    contract_type: ContractType
    status: ContractStatus = ContractStatus.DRAFT
    start_date: date
    effective_date: date | None = None
    expiry_date: date
    notice_period_days: int = Field(ge=0, le=730)
    value: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    uplift: str | None = Field(default=None, max_length=100)
    auto_renewal: bool = False
    next_action_text: str | None = Field(default=None, max_length=300)
    next_action_owner_id: uuid.UUID | None = None
    next_action_due: date | None = None
    category: ContractCategory
    source_reference: str | None = Field(
        default=None, max_length=500, pattern=SOURCE_REFERENCE_PATTERN
    )
    confidential: bool = False
    # Set when the user saw possible duplicates and confirmed this is not one (audited).
    duplicate_acknowledged: bool = False

    @field_validator("currency")
    @classmethod
    def check_currency(cls, v: str | None) -> str | None:
        return validate_iso4217_currency(v)


class ContractUpdate(StrictSchema):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    owner_user_id: uuid.UUID | None = None
    contract_type: ContractType | None = None
    status: ContractStatus | None = None
    start_date: date | None = None
    effective_date: date | None = None
    expiry_date: date | None = None
    notice_period_days: int | None = Field(default=None, ge=0, le=730)
    value: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    uplift: str | None = Field(default=None, max_length=100)
    auto_renewal: bool | None = None
    next_action_text: str | None = Field(default=None, max_length=300)
    next_action_owner_id: uuid.UUID | None = None
    next_action_due: date | None = None
    category: ContractCategory | None = None
    source_reference: str | None = Field(
        default=None, max_length=500, pattern=SOURCE_REFERENCE_PATTERN
    )
    confidential: bool | None = None

    @field_validator("currency")
    @classmethod
    def check_currency(cls, v: str | None) -> str | None:
        return validate_iso4217_currency(v)

    @model_validator(mode="after")
    def reject_null_category(self) -> "ContractUpdate":
        """Category and confidential may be changed but not cleared; source_reference may be cleared with null."""
        if "category" in self.model_fields_set and self.category is None:
            raise ValueError("category cannot be null.")
        if "confidential" in self.model_fields_set and self.confidential is None:
            raise ValueError("confidential cannot be null.")
        return self


class ActivityEventOut(OrmSchema):
    id: uuid.UUID
    action: str
    label: str
    actor: UserSummary
    occurred_at: datetime


class AmendmentFieldChangeOut(OrmSchema):
    model_config = ConfigDict(from_attributes=True, extra="ignore", populate_by_name=True)

    field: str
    from_value: str | None = Field(default=None, alias="from", serialization_alias="from")
    to_value: str | None = Field(default=None, alias="to", serialization_alias="to")


class AmendmentApproverOut(OrmSchema):
    user: UserSummary
    role: str
    decided_at: datetime | None = None


class AmendmentRegisterItemOut(OrmSchema):
    cycle_id: uuid.UUID
    approved_at: datetime | None = None
    version_no: int | None = None
    change_summary: str | None = None
    changed_fields: list[AmendmentFieldChangeOut]
    requested_by: UserSummary
    approvers: list[AmendmentApproverOut]

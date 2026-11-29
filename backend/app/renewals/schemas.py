"""Pydantic schemas for the renewals domain (CC-04)."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import ConfigDict, Field, computed_field, field_validator

from app.contracts.buckets import business_today
from app.core.currencies import validate_iso4217_currency

from app.core.enums import (
    ApprovalStatus,
    ApproverRole,
    NoticeMethod,
    RenewalCaseStatus,
    RenewalDecision,
)
from app.core.schemas import StrictSchema


class StartRenewalRequest(StrictSchema):
    reason: str = Field(..., min_length=1, max_length=2000)


class RenewalReviewerIn(StrictSchema):
    user_id: uuid.UUID
    role: ApproverRole
    sequence: int | None = Field(default=None, ge=1)
    due_date: date | None = None


class RenewalReviewersPutRequest(StrictSchema):
    reviewers: list[RenewalReviewerIn] = Field(..., min_length=1)


class RenewalReviewDecisionRequest(StrictSchema):
    decision: ApprovalStatus
    reason: str | None = Field(default=None, max_length=2000)
    expected_version_id: uuid.UUID


class RenewalRecommendationRequest(StrictSchema):
    recommendation: RenewalDecision
    reason: str = Field(..., min_length=1, max_length=2000)


class RenewalFinalDecisionRequest(StrictSchema):
    decision: RenewalDecision
    reason: str = Field(..., min_length=1, max_length=2000)
    new_expiry_date: date | None = None
    new_notice_period_days: int | None = Field(default=None, ge=0)


class RenewalNoticeRequest(StrictSchema):
    sent_at: datetime
    method: NoticeMethod
    reference: str = Field(..., min_length=1, max_length=200)


class ResubmitRenewalRequest(StrictSchema):
    note: str = Field(..., min_length=1, max_length=2000)
    proposed_value: Decimal | None = Field(default=None, ge=0)
    proposed_currency: str | None = Field(default=None, min_length=3, max_length=3)
    proposed_expiry_date: date | None = None
    proposed_notice_period_days: int | None = Field(default=None, ge=0)

    @field_validator("proposed_currency")
    @classmethod
    def check_proposed_currency(cls, v: str | None) -> str | None:
        return validate_iso4217_currency(v)


class DueRenewalItemOut(StrictSchema):
    contract_id: uuid.UUID
    contract_ref: str
    title: str
    supplier_name: str
    status: str
    expiry_date: date
    notice_deadline: date
    days_to_notice: int
    renewal_state: str
    renewal_case_id: uuid.UUID | None = None


class RenewalReviewOut(StrictSchema):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    renewal_case_id: uuid.UUID
    reviewer_user_id: uuid.UUID
    reviewer_role: ApproverRole
    sequence: int
    status: ApprovalStatus
    decision_reason: str | None = None
    contract_version_id: uuid.UUID | None = None
    decided_at: datetime | None = None
    due_date: date | None = None

    @computed_field
    @property
    def is_overdue(self) -> bool:
        return (
            self.status in (ApprovalStatus.PENDING, ApprovalStatus.IN_REVIEW)
            and self.due_date is not None
            and self.due_date < business_today()
        )


class RenewalCaseOut(StrictSchema):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    contract_id: uuid.UUID
    status: RenewalCaseStatus
    started_by: uuid.UUID
    started_at: datetime
    reason: str
    recommendation: RenewalDecision | None = None
    recommendation_reason: str | None = None
    recommended_by: uuid.UUID | None = None
    recommended_at: datetime | None = None
    decision: RenewalDecision | None = None
    decision_reason: str | None = None
    decided_by: uuid.UUID | None = None
    decided_at: datetime | None = None
    new_expiry_date: date | None = None
    new_notice_period_days: int | None = None
    notice_sent_at: datetime | None = None
    notice_method: NoticeMethod | None = None
    notice_reference: str | None = None
    notice_on_time: bool | None = None
    resubmit_note: str | None = None
    proposed_value: float | None = None
    proposed_currency: str | None = None
    proposed_expiry_date: date | None = None
    proposed_notice_period_days: int | None = None
    returned_at_version_no: int | None = None
    resubmit_count: int = 0
    last_return_reasons: list[dict[str, str | None]] | None = None
    version: int
    created_at: datetime
    updated_at: datetime
    reviews: list[RenewalReviewOut] = Field(default_factory=list)

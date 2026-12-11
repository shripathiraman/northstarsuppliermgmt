"""Pydantic request and response schemas for the unified ReviewCycle workflow (CC-06)."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import Field, computed_field, field_validator, model_validator

from app.auth.schemas import UserSummary
from app.contracts.buckets import business_today
from app.core.currencies import validate_iso4217_currency
from app.core.enums import (
    ApproverRole,
    ContractCategory,
    ContractStatus,
    NoticeMethod,
    RenewalDecision,
    ReviewCyclePurpose,
    ReviewCycleStatus,
    ReviewDecisionCategory,
    ReviewStepDecision,
    ReviewStepStatus,
)
from app.core.schemas import OrmSchema, StrictSchema

# ---------------------------------------------------------------------------
# Cycle creation & step assignment
# ---------------------------------------------------------------------------


class ReviewCycleCreate(StrictSchema):
    """Open a new ReviewCycle on a contract (INITIAL_APPROVAL, AMENDMENT, or RENEWAL)."""

    contract_id: uuid.UUID
    purpose: ReviewCyclePurpose
    contract_version_id: uuid.UUID | None = None
    # Proposed commercial/term changes (for AMENDMENT or RENEWAL)
    proposed_value: Decimal | None = Field(default=None, ge=0)
    proposed_currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    proposed_start_date: date | None = None
    proposed_expiry_date: date | None = None
    proposed_notice_period_days: int | None = Field(default=None, ge=0, le=730)
    proposed_uplift: str | None = Field(default=None, max_length=100)
    proposed_auto_renewal: bool | None = None
    change_summary: str | None = Field(default=None, max_length=2000)

    @field_validator("proposed_currency")
    @classmethod
    def check_currency(cls, v: str | None) -> str | None:
        return validate_iso4217_currency(v)


class ReviewStepIn(StrictSchema):
    """One sequential step assignment when configuring a ReviewCycle."""

    reviewer_user_id: uuid.UUID
    role: ApproverRole
    sequence: int | None = Field(default=None, ge=1)
    due_date: date | None = None


class ReviewStepsPutRequest(StrictSchema):
    """Replace the step roster on an OPEN ReviewCycle."""

    steps: list[ReviewStepIn] = Field(min_length=1, max_length=10)


class ReviewStepOut(OrmSchema):
    id: uuid.UUID
    cycle_id: uuid.UUID
    reviewer_user_id: uuid.UUID
    role: ApproverRole
    sequence: int
    status: ReviewStepStatus
    due_date: date | None = None
    checklist: dict[str, bool] | None = None
    decision: ReviewStepDecision | None = None
    decision_category: ReviewDecisionCategory | None = None
    decision_reason: str | None = None
    owner_response: str | None = None
    responded_at: datetime | None = None
    decided_at: datetime | None = None
    delegated_from_user_id: uuid.UUID | None = None
    delegated_at: datetime | None = None
    reviewer: UserSummary
    delegated_from: UserSummary | None = None

    @computed_field
    @property
    def is_overdue(self) -> bool:
        return (
            self.status in (ReviewStepStatus.PENDING, ReviewStepStatus.IN_REVIEW)
            and self.due_date is not None
            and self.due_date < business_today()
        )


class ReviewRoundEventOut(OrmSchema):
    id: uuid.UUID
    cycle_id: uuid.UUID
    round_no: int
    event_type: str
    actor_user_id: uuid.UUID | None = None
    actor: UserSummary | None = None
    step_id: uuid.UUID | None = None
    role: ApproverRole | None = None
    decision: str | None = None
    decision_category: str | None = None
    reason: str | None = None
    owner_response: str | None = None
    version_no: int | None = None
    payload: dict | None = None
    created_at: datetime


class ReviewCycleOut(OrmSchema):
    id: uuid.UUID
    contract_id: uuid.UUID
    round_no: int
    current_round: int
    purpose: ReviewCyclePurpose
    status: ReviewCycleStatus
    contract_version_id: uuid.UUID | None = None
    baseline_version_id: uuid.UUID | None = None
    created_by: uuid.UUID
    submitted_by: uuid.UUID | None = None
    submitted_at: datetime | None = None
    closed_at: datetime | None = None
    proposed_value: float | None = None
    proposed_currency: str | None = None
    proposed_start_date: date | None = None
    proposed_expiry_date: date | None = None
    proposed_notice_period_days: int | None = None
    proposed_uplift: str | None = None
    proposed_auto_renewal: bool | None = None
    change_summary: str | None = None
    renewal_decision: str | None = None
    renewal_decision_reason: str | None = None
    renewal_decided_by: uuid.UUID | None = None
    renewal_decided_at: datetime | None = None
    new_expiry_date: date | None = None
    new_notice_period_days: int | None = None
    notice_sent_at: datetime | None = None
    notice_method: str | None = None
    notice_reference: str | None = None
    notice_on_time: bool | None = None
    version: int
    created_at: datetime
    updated_at: datetime
    steps: list[ReviewStepOut] = Field(default_factory=list)
    round_events: list[ReviewRoundEventOut] = Field(default_factory=list)


class ReadinessOut(OrmSchema):
    """Single source of truth for the Submit-for-review entry gate (API + UI)."""

    can_submit: bool
    blocking_reasons: list[str]
    required_roles: list[ApproverRole]
    suggested_due_date: date
    cycle: ReviewCycleOut | None = None
    history: list[ReviewCycleOut] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Reviewer Screen (review-view), Decisions & Delegation
# ---------------------------------------------------------------------------


class DiffLineOut(OrmSchema):
    field: str
    label: str
    previous: str | None = None
    current: str | None = None


class KeyTermsCardOut(OrmSchema):
    value: float | None = None
    currency: str | None = None
    uplift: str | None = None
    start_date: date
    expiry_date: date
    notice_period_days: int
    notice_deadline: date
    auto_renewal: bool


class ChecklistItemOut(OrmSchema):
    key: str
    label: str
    checked: bool = False


class ReviewViewOut(OrmSchema):
    """Full reviewer screen payload for GET /review-cycles/{id}/review-view."""

    cycle_id: uuid.UUID
    contract_id: uuid.UUID
    contract_ref: str
    contract_title: str
    category: ContractCategory | None = None
    purpose: ReviewCyclePurpose
    status: ReviewCycleStatus
    current_round: int
    document_version_id: uuid.UUID | None = None
    document_version_no: int | None = None
    document_file_name: str | None = None
    document_mime_type: str | None = None
    document_note: str | None = None
    baseline_version_no: int | None = None
    new_document_uploaded: bool = False
    what_changed: list[DiffLineOut] = Field(default_factory=list)
    key_terms: KeyTermsCardOut
    active_step: ReviewStepOut | None = None
    my_step: ReviewStepOut | None = None
    checklist: list[ChecklistItemOut] = Field(default_factory=list)
    recorded_decision_current_round: ReviewStepDecision | None = None
    recorded_at_current_round: datetime | None = None
    recorded_reason_current_round: str | None = None
    round_events: list[ReviewRoundEventOut] = Field(default_factory=list)


class ReviewStepDecisionRequest(StrictSchema):
    decision: ReviewStepDecision
    decision_category: ReviewDecisionCategory | None = None
    decision_reason: str | None = Field(default=None, max_length=2000)
    checklist: dict[str, bool] | None = None
    expected_version_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def require_category_and_reason_on_return_or_reject(self) -> "ReviewStepDecisionRequest":
        if self.decision in (ReviewStepDecision.RETURN, ReviewStepDecision.REJECT):
            if self.decision_category is None:
                raise ValueError("decision_category is required when returning or rejecting.")
            if not self.decision_reason or not self.decision_reason.strip():
                raise ValueError("decision_reason is required when returning or rejecting.")
        return self


class ReviewStepDelegateRequest(StrictSchema):
    delegatee_user_id: uuid.UUID
    reason: str = Field(min_length=3, max_length=1000)


# ---------------------------------------------------------------------------
# Return & Resubmit loop
# ---------------------------------------------------------------------------


class StepOwnerResponseIn(StrictSchema):
    step_id: uuid.UUID
    owner_response: str = Field(min_length=1, max_length=2000)


class ReviewCycleResubmitRequest(StrictSchema):
    """Resubmit a RETURNED ReviewCycle after resolving via new version and/or written responses."""

    contract_version_id: uuid.UUID | None = None
    step_responses: list[StepOwnerResponseIn] = Field(default_factory=list)
    proposed_value: Decimal | None = Field(default=None, ge=0)
    proposed_currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    proposed_start_date: date | None = None
    proposed_expiry_date: date | None = None
    proposed_notice_period_days: int | None = Field(default=None, ge=0, le=730)
    proposed_uplift: str | None = Field(default=None, max_length=100)
    proposed_auto_renewal: bool | None = None
    change_summary: str | None = Field(default=None, max_length=2000)

    @field_validator("proposed_currency")
    @classmethod
    def check_currency(cls, v: str | None) -> str | None:
        return validate_iso4217_currency(v)


# ---------------------------------------------------------------------------
# Renewal Outcome & Notice Proof & Due list
# ---------------------------------------------------------------------------


class RenewalOutcomeRequest(StrictSchema):
    decision: RenewalDecision
    reason: str = Field(min_length=3, max_length=2000)
    new_expiry_date: date | None = None
    new_notice_period_days: int | None = Field(default=None, ge=0, le=730)


class ReviewNoticeRequest(StrictSchema):
    sent_at: datetime
    method: NoticeMethod
    reference: str = Field(min_length=1, max_length=200)


class DueReviewItemOut(OrmSchema):
    contract_id: uuid.UUID
    contract_ref: str
    title: str
    supplier_name: str
    status: ContractStatus
    expiry_date: date
    notice_deadline: date
    days_to_notice: int
    cycle_id: uuid.UUID | None = None
    cycle_purpose: ReviewCyclePurpose | None = None
    cycle_status: ReviewCycleStatus | None = None
    renewal_decision: str | None = None
    active_step_role: ApproverRole | None = None
    active_step_due_date: date | None = None

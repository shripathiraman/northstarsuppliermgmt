from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from pydantic import ConfigDict, Field, model_validator

from backend.app.schemas.common import RequestModel


class ContractType(StrEnum):
    SERVICES = "SERVICES"
    LICENCE = "LICENCE"
    SLA = "SLA"
    SUPPLY = "SUPPLY"
    OTHER = "OTHER"


class ContractStatus(StrEnum):
    DRAFT = "DRAFT"
    IN_REVIEW = "IN_REVIEW"
    APPROVED = "APPROVED"
    SIGNED = "SIGNED"
    ACTIVE = "ACTIVE"
    TERMINATED = "TERMINATED"


class ContractCreate(RequestModel):
    title: str = Field(min_length=3, max_length=200)
    supplier_id: UUID
    owner_user_id: UUID
    contract_type: ContractType
    status: ContractStatus = ContractStatus.DRAFT
    start_date: date
    expiry_date: date
    notice_period_days: int = Field(ge=0, le=730)
    value: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    next_action_text: str | None = Field(default=None, max_length=300)
    next_action_owner_id: UUID | None = None
    next_action_due: date | None = None


class ContractUpdate(RequestModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    owner_user_id: UUID | None = None
    status: ContractStatus | None = None
    start_date: date | None = None
    expiry_date: date | None = None
    notice_period_days: int | None = Field(default=None, ge=0, le=730)
    value: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    next_action_text: str | None = Field(default=None, max_length=300)
    next_action_owner_id: UUID | None = None
    next_action_due: date | None = None

    @model_validator(mode="after")
    def reject_empty_patch(self) -> "ContractUpdate":
        if not self.model_fields_set:
            raise ValueError("at least one field must be provided")
        for field in (
            "title",
            "owner_user_id",
            "status",
            "start_date",
            "expiry_date",
            "notice_period_days",
        ):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class ContractResponse(RequestModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    contract_ref: str
    title: str
    supplier_id: UUID
    owner_user_id: UUID
    contract_type: ContractType
    status: ContractStatus
    start_date: date
    expiry_date: date
    notice_period_days: int
    notice_deadline: date
    value: Decimal | None
    currency: str | None
    next_action_text: str | None
    next_action_owner_id: UUID | None
    next_action_due: date | None
    created_at: datetime
    updated_at: datetime

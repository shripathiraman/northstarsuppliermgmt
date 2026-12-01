"""Supplier request and response schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from pydantic import Field, computed_field, field_validator

from app.core.enums import DocumentType, SupplierRisk, SupplierStatus
from app.core.schemas import OrmSchema, StrictSchema, ValidEmail
from app.suppliers.countries import REQUIRED_COUNTRY_MESSAGE, ValidCountryCode

if TYPE_CHECKING:
    from app.contracts.schemas import ContractListItemOut


class SupplierCreate(StrictSchema):
    name: str = Field(min_length=2, max_length=150)
    country: ValidCountryCode
    category: str = Field(min_length=1, max_length=80)
    erp_reference: str | None = Field(default=None, max_length=40)
    contact_name: str | None = Field(default=None, max_length=120)
    contact_email: ValidEmail | None = None


class SupplierUpdate(StrictSchema):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    country: ValidCountryCode | None = None
    category: str | None = Field(default=None, min_length=1, max_length=80)
    erp_reference: str | None = Field(default=None, max_length=40)
    contact_name: str | None = Field(default=None, max_length=120)
    contact_email: ValidEmail | None = None
    status: SupplierStatus | None = None
    risk_rating: SupplierRisk | None = None
    risk_note: str | None = Field(default=None, max_length=300)

    @field_validator("country", mode="before")
    @classmethod
    def _reject_null_country(cls, value: object) -> object:
        if value is None:
            raise ValueError(REQUIRED_COUNTRY_MESSAGE)
        return value


class SupplierStatusChange(StrictSchema):
    status: SupplierStatus
    reason: str | None = Field(default=None, max_length=300)


class SupplierOut(OrmSchema):
    id: uuid.UUID
    supplier_code: str
    name: str
    country: str
    category: str
    erp_reference: str | None = None
    contact_name: str | None = None
    contact_email: ValidEmail | None = None
    status: SupplierStatus
    risk_rating: SupplierRisk | None = None
    risk_note: str | None = None
    status_reason: str | None = None
    status_changed_at: datetime | None = None
    visible_contract_count: int = 0
    compliance_expired: bool = False
    version: int = 1
    created_at: datetime
    updated_at: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def erp_verified(self) -> bool:
        """False for manually entered suppliers without an ERP reference (shown as Unverified)."""
        return self.erp_reference is not None


class ErpSupplierOut(OrmSchema):
    """A supplier record from the (simulated) ERP master."""

    erp_reference: str
    name: str
    country: str
    category: str
    contact_name: str | None = None
    contact_email: str | None = None
    already_registered: bool = False
    supplier_code: str | None = None


class CurrencyTotalOut(OrmSchema):
    currency: str
    total: Decimal


class SupplierOverviewTotalsOut(OrmSchema):
    visible_contract_count: int
    value_by_currency: list[CurrencyTotalOut]
    next_notice_deadline: date | None = None
    renewals_due_90d: int
    open_review_cycles: int


class ComplianceDocumentOut(OrmSchema):
    id: uuid.UUID
    title: str
    doc_type: DocumentType
    expiry_date: date
    days_remaining: int


class SupplierComplianceOut(OrmSchema):
    expired: list[ComplianceDocumentOut] = Field(default_factory=list)
    expiring_60d: list[ComplianceDocumentOut] = Field(default_factory=list)


class SupplierOverviewOut(OrmSchema):
    supplier: SupplierOut
    contracts: list[ContractListItemOut]
    totals: SupplierOverviewTotalsOut
    compliance_expired: bool = False
    compliance: SupplierComplianceOut = Field(default_factory=SupplierComplianceOut)

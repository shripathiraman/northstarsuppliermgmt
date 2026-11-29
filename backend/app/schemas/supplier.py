import re
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import ConfigDict, Field, field_validator, model_validator

from backend.app.schemas.common import PageResponse, RequestModel


class SupplierStatus(StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


class SupplierCreate(RequestModel):
    name: str = Field(min_length=2, max_length=150)
    country: str = Field(pattern=r"^[A-Z]{2}$")
    category: str = Field(min_length=1, max_length=80)
    erp_reference: str | None = Field(default=None, max_length=40)
    contact_name: str | None = Field(default=None, max_length=120)
    contact_email: str | None = Field(default=None, max_length=254)

    @field_validator("name", "category", mode="before")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("country", mode="before")
    @classmethod
    def normalize_country(cls, value: str) -> str:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("erp_reference", "contact_name", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator("contact_email", mode="before")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            return value.strip().lower() or None
        return value

    @field_validator("contact_email")
    @classmethod
    def validate_email(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+",
            value,
        ):
            raise ValueError("must be a valid email address")
        return value


class SupplierUpdate(RequestModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    category: str | None = Field(default=None, min_length=1, max_length=80)
    erp_reference: str | None = Field(default=None, max_length=40)
    contact_name: str | None = Field(default=None, max_length=120)
    contact_email: str | None = Field(default=None, max_length=254)
    status: SupplierStatus | None = None

    @field_validator("name", "category", mode="before")
    @classmethod
    def strip_required_text(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("country", mode="before")
    @classmethod
    def normalize_country(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("erp_reference", "contact_name", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator("contact_email", mode="before")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            return value.strip().lower() or None
        return value

    @field_validator("contact_email")
    @classmethod
    def validate_email(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+",
            value,
        ):
            raise ValueError("must be a valid email address")
        return value

    @model_validator(mode="after")
    def reject_empty_patch(self) -> "SupplierUpdate":
        if not self.model_fields_set:
            raise ValueError("at least one field must be provided")
        for field in ("name", "country", "category", "status"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class SupplierResponse(RequestModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    supplier_code: str
    name: str
    country: str
    category: str
    erp_reference: str | None
    contact_name: str | None
    contact_email: str | None
    status: SupplierStatus
    created_at: datetime


class SupplierPage(PageResponse[SupplierResponse]):
    pass

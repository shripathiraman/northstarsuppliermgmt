"""Supplier request and response schemas."""

import uuid
from datetime import datetime

from pydantic import Field

from app.models.enums import SupplierStatus
from app.schemas.common import OrmSchema, StrictSchema, ValidEmail


class SupplierCreate(StrictSchema):
    name: str = Field(min_length=2, max_length=150)
    country: str = Field(pattern=r"^[A-Z]{2}$")
    category: str = Field(min_length=1, max_length=80)
    erp_reference: str | None = Field(default=None, max_length=40)
    contact_name: str | None = Field(default=None, max_length=120)
    contact_email: ValidEmail | None = None


class SupplierUpdate(StrictSchema):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    category: str | None = Field(default=None, min_length=1, max_length=80)
    erp_reference: str | None = Field(default=None, max_length=40)
    contact_name: str | None = Field(default=None, max_length=120)
    contact_email: ValidEmail | None = None
    status: SupplierStatus | None = None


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
    created_at: datetime

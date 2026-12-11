"""Authentication and user schemas."""

import uuid
from datetime import datetime

from pydantic import Field, field_validator, model_validator

from app.core.enums import UserRole
from app.core.schemas import OrmSchema, StrictSchema, ValidEmail


def _clean_full_name(value: str) -> str:
    cleaned = value.strip()
    if len(cleaned) < 2:
        raise ValueError("Full name must contain at least 2 non-whitespace characters.")
    return cleaned


def _clean_department(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _validate_password_value(value: str) -> str:
    if not value.strip():
        raise ValueError("Password cannot be blank.")
    return value


class LoginRequest(StrictSchema):
    email: ValidEmail
    password: str


class UserSummary(OrmSchema):
    id: uuid.UUID
    full_name: str
    email: ValidEmail
    role: UserRole
    department: str | None = None


class UserLookupOut(OrmSchema):
    """Picker entry for owner, step and delegate selection. No email (CC-15 D3)."""

    id: uuid.UUID
    full_name: str
    role: UserRole
    department: str | None = None


class UserDetailOut(UserSummary):
    active: bool
    version: int = 1
    created_at: datetime
    updated_at: datetime


class UserCreate(StrictSchema):
    full_name: str = Field(min_length=2, max_length=120)
    email: ValidEmail
    role: UserRole
    department: str | None = Field(default=None, max_length=80)
    password: str = Field(min_length=8, max_length=128)
    active: bool = True

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        return _clean_full_name(value)

    @field_validator("department")
    @classmethod
    def validate_department(cls, value: str | None) -> str | None:
        return _clean_department(value)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return _validate_password_value(value)


class UserUpdate(StrictSchema):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    email: ValidEmail | None = None
    role: UserRole | None = None
    department: str | None = Field(default=None, max_length=80)
    password: str | None = Field(default=None, min_length=8, max_length=128)
    active: bool | None = None

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "UserUpdate":
        for field_name in ("full_name", "email", "role", "password", "active"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null.")
        return self

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str | None) -> str | None:
        return _clean_full_name(value) if value is not None else None

    @field_validator("department")
    @classmethod
    def validate_department(cls, value: str | None) -> str | None:
        return _clean_department(value)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str | None) -> str | None:
        return _validate_password_value(value) if value is not None else None


class LoginResponse(OrmSchema):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserSummary

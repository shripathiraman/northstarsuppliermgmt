from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import ConfigDict, Field

from backend.app.schemas.common import RequestModel


class UserRole(StrEnum):
    PROCUREMENT = "PROCUREMENT"
    LEGAL = "LEGAL"
    FINANCE = "FINANCE"
    SECURITY = "SECURITY"
    BUSINESS_OWNER = "BUSINESS_OWNER"
    ADMIN = "ADMIN"


class LoginRequest(RequestModel):
    email: str = Field(
        min_length=3,
        max_length=254,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    )
    password: str = Field(min_length=1, max_length=256)


class UserSummaryResponse(RequestModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    email: str = Field(
        min_length=3,
        max_length=254,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    )
    role: UserRole
    department: str | None = None


class LoginResponse(RequestModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserSummaryResponse

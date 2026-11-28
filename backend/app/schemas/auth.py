"""Authentication and user schemas."""

import uuid

from app.models.enums import UserRole
from app.schemas.common import OrmSchema, StrictSchema, ValidEmail


class LoginRequest(StrictSchema):
    email: ValidEmail
    password: str


class UserSummary(OrmSchema):
    id: uuid.UUID
    full_name: str
    email: ValidEmail
    role: UserRole
    department: str | None = None


class LoginResponse(OrmSchema):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserSummary

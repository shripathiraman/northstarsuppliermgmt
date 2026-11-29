"""Common Pydantic base schemas, email validation, and pagination."""

from typing import Annotated

from email_validator import EmailNotValidError, validate_email
from pydantic import AfterValidator, BaseModel, ConfigDict


def _validate_email_allow_test(value: str) -> str:
    """Validate RFC email syntax while permitting reserved .test domains."""
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Please enter a valid email address.")
    if len(cleaned) > 254:
        raise ValueError("Email address must not exceed 254 characters.")
    try:
        info = validate_email(cleaned, check_deliverability=False, test_environment=True)
    except EmailNotValidError as exc:
        raise ValueError(f"Please enter a valid email address ({exc}).") from exc
    return info.normalized


ValidEmail = Annotated[str, AfterValidator(_validate_email_allow_test)]


class StrictSchema(BaseModel):
    """Request base schema forbidding unknown or read-only fields."""

    model_config = ConfigDict(extra="forbid")


class OrmSchema(BaseModel):
    """Response base schema supporting ORM attribute loading."""

    model_config = ConfigDict(from_attributes=True)


class ErrorDetail(BaseModel):
    field: str
    issue: str


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[ErrorDetail] = []


class ErrorResponse(BaseModel):
    error: ErrorBody


class PaginatedResponse[T](BaseModel):
    items: list[T]
    page: int
    size: int
    total: int

from pydantic import Field

from backend.app.schemas.common import AppModel


class ErrorDetail(AppModel):
    field: str
    issue: str


class ErrorInfo(AppModel):
    code: str
    message: str
    details: list[ErrorDetail] = Field(default_factory=list)


class ErrorResponse(AppModel):
    error: ErrorInfo

"""Application error types and unified error-response formatting (AC-X.1)."""

from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

READ_ONLY_FIELDS = {"notice_deadline", "contract_ref", "supplier_code"}


class AppError(Exception):
    """Domain or HTTP error serialized in the standard Northstar error envelope."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or []


def error_payload(
    code: str,
    message: str,
    details: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Build `{ "error": { "code", "message", "details": [] } }`."""
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or [],
        }
    }


def register_exception_handlers(app: FastAPI) -> None:
    """Attach global exception handlers so every 4xx/5xx uses the standard envelope."""

    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(exc.code, exc.message, exc.details),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        details: list[dict[str, str]] = []
        read_only_hit: list[str] = []
        for err in exc.errors():
            loc = [str(part) for part in err.get("loc", ()) if part not in {"body", "query", "path"}]
            field = ".".join(loc) if loc else "request"
            issue = err.get("msg", "Invalid value")
            if issue.startswith("Value error, "):
                issue = issue[len("Value error, "):]
            details.append({"field": field, "issue": issue})
            if err.get("type") == "extra_forbidden" and loc and loc[-1] in READ_ONLY_FIELDS:
                read_only_hit.append(loc[-1])

        if read_only_hit:
            code = "READ_ONLY_FIELD"
            message = f"Read-only field(s) cannot be set by client: {', '.join(read_only_hit)}."
        elif len(details) == 1:
            code = "VALIDATION_ERROR"
            message = details[0]["issue"]
        else:
            code = "VALIDATION_ERROR"
            message = "Request validation failed. Please check the highlighted fields."

        return JSONResponse(
            status_code=422,
            content=error_payload(code, message, details),
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(_: Request, exc: HTTPException) -> JSONResponse:
        code_map = {
            401: "UNAUTHORIZED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            409: "CONFLICT",
            413: "FILE_TOO_LARGE",
            415: "UNSUPPORTED_FILE_TYPE",
            422: "VALIDATION_ERROR",
            503: "STORAGE_UNAVAILABLE",
        }
        code = code_map.get(exc.status_code, "HTTP_ERROR")
        message = exc.detail if isinstance(exc.detail, str) else "Request failed."
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(code, message, []),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_: Request, __: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content=error_payload("INTERNAL_ERROR", "An unexpected error occurred.", []),
        )

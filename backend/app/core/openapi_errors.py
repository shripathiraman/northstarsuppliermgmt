"""Declare the error envelope in OpenAPI (CC-15 D5).

Every error leaves the API as ``ErrorResponse`` (see ``core/exceptions.py``), but FastAPI
documents only the success shape and its own 422 model. ``declare_error_responses`` patches
the generated document once, deriving each operation's error statuses from what the document
already says about it:

- 401, 403: the operation has ``security`` (it depends on ``get_current_user``).
- 404: the path has parameters (unknown or invisible resources return 404).
- 409, 428: the operation takes ``If-Match``; 409 also for ``Idempotency-Key`` (key reuse).
- 422: the operation takes parameters or a body (our handler rewrites validation errors).
- Any 4xx a route declares itself with ``responses=`` (e.g. 429 on the rate-limited routes,
  401 on login) keeps its description and gets the envelope schema.

Working on the document, not on FastAPI's route objects, keeps this independent of FastAPI
internals.
"""

from typing import Any

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

from app.core.schemas import ErrorResponse

_DESCRIPTIONS = {
    "401": "Not signed in, or the token is invalid or expired",
    "403": "The signed-in user's role may not do this",
    "404": "Not found, or not visible to the signed-in user",
    "409": "Version conflict, or an Idempotency-Key reused with a different request",
    "422": "Validation failed; `details` lists the fields",
    "428": "If-Match header required",
}
_METHODS = {"get", "put", "post", "delete", "patch", "head", "options"}


def _statuses_for(path: str, operation: dict[str, Any]) -> list[str]:
    params = operation.get("parameters", [])
    headers = {p["name"].lower() for p in params if p.get("in") == "header"}
    statuses: list[str] = []
    if operation.get("security"):
        statuses += ["401", "403"]
    if "{" in path:
        statuses.append("404")
    if "if-match" in headers or "idempotency-key" in headers:
        statuses.append("409")
    if params or "requestBody" in operation:
        statuses.append("422")
    if "if-match" in headers:
        statuses.append("428")
    return statuses


def add_error_envelope(spec: dict[str, Any]) -> dict[str, Any]:
    """Patch an OpenAPI document in place so every error response uses ``ErrorResponse``."""
    schemas = spec.setdefault("components", {}).setdefault("schemas", {})
    error_schema = ErrorResponse.model_json_schema(ref_template="#/components/schemas/{model}")
    schemas.update(error_schema.pop("$defs", {}))
    schemas[ErrorResponse.__name__] = error_schema
    content = {"application/json": {"schema": {"$ref": f"#/components/schemas/{ErrorResponse.__name__}"}}}

    for path, path_item in spec.get("paths", {}).items():
        for method, operation in path_item.items():
            if method not in _METHODS:
                continue
            responses = operation.setdefault("responses", {})
            for status in _statuses_for(path, operation):
                responses.setdefault(status, {"description": _DESCRIPTIONS[status]})
            for status, response in responses.items():
                if status.startswith("4"):
                    if status == "422":
                        response["description"] = _DESCRIPTIONS["422"]
                    response["content"] = content

    schemas.pop("HTTPValidationError", None)
    schemas.pop("ValidationError", None)
    return spec


def declare_error_responses(app: FastAPI) -> None:
    """Make ``app.openapi()`` document the error envelope."""

    def openapi() -> dict[str, Any]:
        if not app.openapi_schema:
            app.openapi_schema = add_error_envelope(
                get_openapi(
                    title=app.title,
                    version=app.version,
                    openapi_version=app.openapi_version,
                    summary=app.summary,
                    description=app.description,
                    routes=app.routes,
                    tags=app.openapi_tags,
                    servers=app.servers,
                )
            )
        return app.openapi_schema

    app.openapi = openapi  # type: ignore[method-assign]

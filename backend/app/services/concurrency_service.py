"""Optimistic locking (If-Match / version) and Idempotency-Key helpers."""

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models.idempotency_key import IdempotencyKey
from app.models.user import User

DEFAULT_IDEMPOTENCY_TTL_HOURS = 24


def parse_if_match(if_match: str | None) -> int | None:
    """Parse an HTTP If-Match header (e.g. '\"3\"', '3', or 'W/\"3\"') into an integer version."""
    if if_match is None:
        return None
    raw = if_match.strip()
    if not raw:
        return None
    if raw.startswith("W/"):
        raw = raw[2:].strip()
    if len(raw) >= 2 and raw.startswith('"') and raw.endswith('"'):
        raw = raw[1:-1].strip()
    if not raw.isdigit():
        raise AppError(
            422,
            "INVALID_IF_MATCH",
            "If-Match header must be a positive integer version or ETag.",
            details=[{"field": "If-Match", "issue": "must be a positive integer version"}],
        )
    version = int(raw)
    if version < 1:
        raise AppError(
            422,
            "INVALID_IF_MATCH",
            "If-Match header must be a positive integer version or ETag.",
            details=[{"field": "If-Match", "issue": "must be >= 1"}],
        )
    return version


def format_etag(version: int) -> str:
    """Format an integer version as a strong HTTP ETag."""
    return f'"{version}"'


def check_expected_version(
    current_version: int,
    expected_version: int | None,
    *,
    entity_label: str,
    error_code: str = "STALE_VERSION",
    required: bool = True,
) -> None:
    """Raise 409 Conflict when the client's expected version is stale.

    When *required* is True (the default) and no version is provided, raises
    428 Precondition Required so callers cannot silently skip the stale-version
    check.  Pass ``required=False`` only from create (POST) paths where there
    is no prior version to match against.
    """
    if expected_version is None:
        if required:
            raise AppError(
                428,
                "IF_MATCH_REQUIRED",
                f"{entity_label} update requires an If-Match header with the current version.",
                details=[{"field": "If-Match", "issue": "missing"}],
            )
        return
    if current_version != expected_version:
        raise AppError(
            409,
            error_code,
            f"{entity_label} was modified by another user. Reload the latest version and try again.",
            details=[
                {
                    "field": "version",
                    "issue": f"expected version {expected_version}, current version is {current_version}",
                }
            ],
        )


def normalize_idempotency_key(raw_key: str | None) -> str | None:
    """Validate and normalize an optional Idempotency-Key header."""
    if raw_key is None:
        return None
    cleaned = raw_key.strip()
    if not cleaned or len(cleaned) > 128:
        raise AppError(
            422,
            "INVALID_IDEMPOTENCY_KEY",
            "Idempotency-Key must be a non-empty string up to 128 characters.",
            details=[{"field": "Idempotency-Key", "issue": "must be 1..128 characters"}],
        )
    return cleaned


def compute_request_hash(payload: Any) -> str:
    """Compute a deterministic SHA-256 hash of a canonical JSON-serializable payload."""
    encoded = json.dumps(
        jsonable_encoder(payload),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def run_idempotent(
    db: Session,
    *,
    actor: User,
    method: str,
    path: str,
    idempotency_key: str | None,
    request_hash: str,
    status_code: int,
    execute: Callable[[], tuple[Any, dict[str, str] | None]],
    ttl_hours: int = DEFAULT_IDEMPOTENCY_TTL_HOURS,
) -> JSONResponse:
    """Execute a mutating operation at most once per (actor, method, path, key).

    `execute` must perform its DB work and flush without committing when an
    idempotency key is present (or commit via this wrapper) so the idempotency
    record and domain mutation commit atomically in the same transaction.
    """
    clean_key = normalize_idempotency_key(idempotency_key)
    if clean_key is None:
        body, extra_headers = execute()
        db.commit()
        return JSONResponse(
            status_code=status_code,
            content=jsonable_encoder(body),
            headers=extra_headers or {},
        )

    scope_lock = f"{actor.id}:{method.upper()}:{path}:{clean_key}"
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:scope_lock, 0))"),
        {"scope_lock": scope_lock},
    )

    now = datetime.now(UTC)
    existing = db.scalar(
        select(IdempotencyKey).where(
            IdempotencyKey.actor_user_id == actor.id,
            IdempotencyKey.method == method.upper(),
            IdempotencyKey.path == path,
            IdempotencyKey.idempotency_key == clean_key,
        )
    )
    if existing is not None:
        if existing.expires_at <= now:
            db.delete(existing)
            db.flush()
        elif existing.request_hash != request_hash:
            raise AppError(
                409,
                "IDEMPOTENCY_KEY_REUSED",
                "Idempotency-Key was already used with a different request payload.",
                details=[{"field": "Idempotency-Key", "issue": "payload mismatch"}],
            )
        else:
            headers = {"Idempotency-Replayed": "true"}
            if isinstance(existing.response_body, dict) and isinstance(
                existing.response_body.get("version"), int
            ):
                headers["ETag"] = format_etag(existing.response_body["version"])
            return JSONResponse(
                status_code=existing.status_code,
                content=existing.response_body,
                headers=headers,
            )

    body, extra_headers = execute()
    encoded_body = jsonable_encoder(body)

    record = IdempotencyKey(
        actor_user_id=actor.id,
        method=method.upper(),
        path=path,
        idempotency_key=clean_key,
        request_hash=request_hash,
        status_code=status_code,
        response_body=encoded_body,
        expires_at=now + timedelta(hours=ttl_hours),
    )
    db.add(record)
    db.commit()

    return JSONResponse(
        status_code=status_code,
        content=encoded_body,
        headers=extra_headers or {},
    )

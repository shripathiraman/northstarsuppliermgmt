"""Optimistic locking (If-Match / version) and Idempotency-Key helpers."""

import hashlib
import json
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import (
    CHAR,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.exceptions import AppError
from app.users.models import User

DEFAULT_IDEMPOTENCY_TTL_HOURS = 24


class IdempotencyKey(Base):
    """Persisted idempotency key and cached response for mutating API calls."""

    __tablename__ = "idempotency_keys"
    __table_args__ = (
        UniqueConstraint(
            "actor_user_id",
            "method",
            "path",
            "idempotency_key",
            name="uq_idempotency_keys_scope",
        ),
        Index("ix_idempotency_keys_expires_at", "expires_at"),
        {"schema": "northstar"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    actor_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("northstar.users.id", ondelete="CASCADE"), nullable=False
    )
    method: Mapped[str] = mapped_column(String(10), nullable=False)
    path: Mapped[str] = mapped_column(String(255), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    response_body: Mapped[Any] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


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
    """Raise 409 Conflict when the client's expected version is stale."""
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


async def run_idempotent(
    db: AsyncSession,
    *,
    actor: User,
    method: str,
    path: str,
    idempotency_key: str | None,
    request_hash: str,
    status_code: int,
    execute: Callable[[], Awaitable[tuple[Any, dict[str, str] | None]]],
    ttl_hours: int = DEFAULT_IDEMPOTENCY_TTL_HOURS,
) -> JSONResponse:
    """Execute a mutating operation at most once per (actor, method, path, key)."""
    clean_key = normalize_idempotency_key(idempotency_key)
    if clean_key is None:
        body, extra_headers = await execute()
        await db.commit()
        return JSONResponse(
            status_code=status_code,
            content=jsonable_encoder(body),
            headers=extra_headers or {},
        )

    scope_lock = f"{actor.id}:{method.upper()}:{path}:{clean_key}"
    await db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:scope_lock, 0))"),
        {"scope_lock": scope_lock},
    )

    now = datetime.now(UTC)
    existing = await db.scalar(
        select(IdempotencyKey).where(
            IdempotencyKey.actor_user_id == actor.id,
            IdempotencyKey.method == method.upper(),
            IdempotencyKey.path == path,
            IdempotencyKey.idempotency_key == clean_key,
        )
    )
    if existing is not None:
        if existing.expires_at <= now:
            await db.delete(existing)
            await db.flush()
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

    body, extra_headers = await execute()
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
    await db.commit()

    return JSONResponse(
        status_code=status_code,
        content=encoded_body,
        headers=extra_headers or {},
    )

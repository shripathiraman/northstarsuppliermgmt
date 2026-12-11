"""Append-only audit trail model, recording helpers, and activity-feed formatting."""

import uuid
from contextvars import ContextVar
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Enum, ForeignKey, Index, String, desc, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column, relationship
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from app.core.database import Base
from app.core.enums import AuditAction
from app.users.models import User

audit_client_var: ContextVar[str | None] = ContextVar("audit_client", default=None)


class AuditClientMiddleware(BaseHTTPMiddleware):
    """Capture X-Northstar-Client header (e.g. 'mcp') into a request-scoped context var."""

    async def dispatch(self, request: Request, call_next):
        header_val = (request.headers.get("X-Northstar-Client") or "").strip().lower()
        token = audit_client_var.set("mcp" if header_val == "mcp" else None)
        try:
            return await call_next(request)
        finally:
            audit_client_var.reset(token)


class AuditEvent(Base):
    """Append-only audit trail event."""

    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_events_contract_occurred", "contract_id", desc("occurred_at")),
        Index("ix_audit_events_entity", "entity_type", "entity_id", desc("occurred_at")),
        {"schema": "northstar"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    contract_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("northstar.contracts.id", ondelete="RESTRICT"), nullable=True
    )
    action: Mapped[AuditAction] = mapped_column(
        Enum(AuditAction, name="audit_action", schema="northstar", create_type=False),
        nullable=False,
    )
    actor_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("northstar.users.id", ondelete="RESTRICT"), nullable=False
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )

    actor = relationship("User", foreign_keys=[actor_user_id])


def record_audit_event(
    db: AsyncSession,
    *,
    entity_type: str,
    entity_id: uuid.UUID,
    action: AuditAction,
    actor_user_id: uuid.UUID,
    contract_id: uuid.UUID | None = None,
    details: dict[str, Any] | None = None,
) -> AuditEvent:
    """Add an append-only audit_events row to the current transaction."""
    merged_details = dict(details) if details else {}
    client = audit_client_var.get()
    if client and "client" not in merged_details:
        merged_details["client"] = client

    event = AuditEvent(
        entity_type=entity_type,
        entity_id=entity_id,
        contract_id=contract_id,
        action=action,
        actor_user_id=actor_user_id,
        occurred_at=func.clock_timestamp(),
        details=merged_details,
    )
    db.add(event)
    return event


async def record_permission_denied(
    db: AsyncSession,
    *,
    actor: User,
    method: str,
    path: str,
    status_code: int,
    error_code: str,
    reason: str,
    entity_type: str = "ACCESS_CONTROL",
    entity_id: uuid.UUID | None = None,
    contract_id: uuid.UUID | None = None,
    extra_details: dict[str, Any] | None = None,
) -> AuditEvent:
    """Persist an append-only PERMISSION_DENIED audit event for a 403/404 denial."""
    details: dict[str, Any] = {
        "method": method,
        "path": path,
        "status_code": status_code,
        "error_code": error_code,
        "actor_role": actor.role.value,
        "reason": reason,
    }
    if extra_details:
        details.update(extra_details)

    event = record_audit_event(
        db,
        entity_type=entity_type,
        entity_id=entity_id or actor.id,
        contract_id=contract_id,
        action=AuditAction.PERMISSION_DENIED,
        actor_user_id=actor.id,
        details=details,
    )
    await db.commit()
    return event


_STATIC_ACTIVITY_LABELS: dict[AuditAction, str] = {
    AuditAction.SUPPLIER_CREATED: "Supplier created",
    AuditAction.SUPPLIER_UPDATED: "Supplier updated",
    AuditAction.LOGIN: "Signed in",
}


def _format_fields_label(prefix: str, details: dict[str, Any]) -> str:
    fields = details.get("changed_fields")
    if isinstance(fields, list) and fields:
        return f"{prefix} ({', '.join(fields)})"
    return prefix


def _format_permission_denied(details: dict[str, Any]) -> str:
    status_code = details.get("status_code")
    method = details.get("method")
    path = details.get("path")
    if status_code and method and path:
        return f"Failed permission attempt ({status_code} {method} {path})"
    if status_code:
        return f"Failed permission attempt ({status_code})"
    return "Failed permission attempt"


def _format_version_uploaded(details: dict[str, Any]) -> str:
    vno = details.get("version_no")
    prefix = "Approved" if details.get("version_status") == "APPROVED" else "Draft"
    return f"{prefix} v{vno} uploaded" if vno is not None else "Version uploaded"


def _format_approval_decided(details: dict[str, Any]) -> str:
    decision = details.get("decision")
    role = details.get("approver_role")
    return f"Review {decision} ({role})" if decision and role else "Approval decision recorded"


def _format_approvers_assigned(details: dict[str, Any]) -> str:
    count = details.get("count")
    previous = details.get("previous")
    added = details.get("added") or []
    removed = details.get("removed") or []
    updated = details.get("updated") or []
    if isinstance(previous, list) and previous and (added or removed or updated):
        parts: list[str] = []
        if added:
            parts.append(f"+{len(added)} added")
        if removed:
            parts.append(f"-{len(removed)} removed")
        if updated:
            parts.append(f"{len(updated)} updated")
        return (
            f"Approvers updated ({count}: {', '.join(parts)})"
            if count is not None
            else "Approvers updated"
        )
    return f"Approvers assigned ({count})" if count is not None else "Approvers assigned"


def _format_with_key(template: str, key: str, fallback: str, details: dict[str, Any]) -> str:
    val = details.get(key)
    return template.format(val=val) if val is not None else fallback


def _truncate(text: str, limit: int = 80) -> str:
    cleaned = " ".join(text.split())
    return cleaned if len(cleaned) <= limit else f"{cleaned[: limit - 1]}…"


def _format_renewal_resubmitted(details: dict[str, Any]) -> str:
    note = details.get("resubmit_note")
    if isinstance(note, str) and note.strip():
        return f"Renewal resubmitted: {_truncate(note)}"
    return "Renewal resubmitted for review"


def _format_renewal_review_decided(details: dict[str, Any]) -> str:
    decision = details.get("decision")
    reason = details.get("reason")
    if decision == "RETURNED":
        if isinstance(reason, str) and reason.strip():
            return f"Renewal review returned: {_truncate(reason)}"
        return "Renewal review returned"
    if decision == "DONE":
        return "Renewal review approved"
    return "Renewal review decided"


def _format_renewal_started(details: dict[str, Any]) -> str:
    reason = details.get("reason")
    if isinstance(reason, str) and reason.strip():
        return f"Renewal started: {_truncate(reason)}"
    return "Renewal started"


def _format_renewal_decided(details: dict[str, Any]) -> str:
    decision = details.get("decision")
    return f"Renewal decision recorded ({decision})" if decision else "Renewal decision recorded"


def _format_renewal_recommended(details: dict[str, Any]) -> str:
    rec = details.get("recommendation")
    return f"Renewal recommendation submitted ({rec})" if rec else "Renewal recommendation submitted"


def _format_supplier_status_changed(details: dict[str, Any]) -> str:
    from_st = details.get("from_status")
    to_st = details.get("to_status")
    reason = details.get("reason")
    base = f"Status {from_st} → {to_st}" if from_st and to_st else "Supplier status changed"
    if isinstance(reason, str) and reason.strip():
        return f"{base}: {_truncate(reason)}"
    return base


def _format_supplier_risk_updated(details: dict[str, Any]) -> str:
    to_risk = details.get("to_risk")
    from_risk = details.get("from_risk")
    if from_risk and to_risk and from_risk != to_risk:
        return f"Risk rating {from_risk} → {to_risk}"
    if to_risk:
        return f"Risk rating set to {to_risk}"
    return "Supplier risk updated"


_ACTIVITY_FORMATTERS: dict[AuditAction, Any] = {
    AuditAction.CONTRACT_CREATED: lambda d: _format_with_key(
        "Contract created ({val})", "contract_ref", "Contract created", d
    ),
    AuditAction.CONTRACT_UPDATED: lambda d: _format_fields_label("Contract updated", d),
    AuditAction.VERSION_UPLOADED: _format_version_uploaded,
    AuditAction.VERSION_APPROVED: lambda d: _format_with_key(
        "Version v{val} approved", "version_no", "Version approved", d
    ),
    AuditAction.SIGNED_COPY_UPLOADED: lambda d: _format_with_key(
        "Signed copy v{val} uploaded", "version_no", "Signed copy uploaded", d
    ),
    AuditAction.APPROVERS_ASSIGNED: _format_approvers_assigned,
    AuditAction.APPROVAL_DECIDED: _format_approval_decided,
    AuditAction.DOCUMENT_VIEWED: lambda d: _format_with_key(
        "Document viewed · v{val}", "version_no", "Document viewed", d
    ),
    AuditAction.USER_CREATED: lambda d: _format_with_key(
        "User created ({val})", "email", "User created", d
    ),
    AuditAction.USER_UPDATED: lambda d: _format_fields_label("User updated", d),
    AuditAction.PERMISSION_DENIED: _format_permission_denied,
    AuditAction.RENEWAL_STARTED: _format_renewal_started,
    AuditAction.RENEWAL_REVIEWERS_ASSIGNED: lambda d: (
        f"Renewal reviewers assigned ({len(d['reviewers'])})"
        if isinstance(d.get("reviewers"), list)
        else "Renewal reviewers assigned"
    ),
    AuditAction.RENEWAL_REVIEW_DECIDED: _format_renewal_review_decided,
    AuditAction.RENEWAL_RESUBMITTED: _format_renewal_resubmitted,
    AuditAction.RENEWAL_RECOMMENDED: _format_renewal_recommended,
    AuditAction.RENEWAL_DECIDED: _format_renewal_decided,
    AuditAction.RENEWAL_NOTICE_RECORDED: lambda d: _format_with_key(
        "Renewal notice proof recorded ({val})", "method", "Renewal notice proof recorded", d
    ),
    AuditAction.RENEWAL_ESCALATED: lambda d: (
        f"Renewal escalated ({d['days_to_notice']}d to notice, round {d.get('resubmit_count', '?')})"
        if d.get("days_to_notice") is not None
        else "Renewal escalated"
    ),
    AuditAction.RENEWAL_CANCELLED: lambda _: "Renewal cancelled",
    AuditAction.REVIEW_CYCLE_CREATED: lambda d: _format_with_key(
        "Review cycle opened ({val})", "purpose", "Review cycle opened", d
    ),
    AuditAction.REVIEW_CYCLE_SUBMITTED: lambda d: _format_with_key(
        "Submitted for review ({val})", "purpose", "Submitted for review", d
    ),
    AuditAction.REVIEW_STEP_DECIDED: lambda d: (
        f"Step {d['decision']} ({d['role']})"
        if d.get("decision") and d.get("role")
        else "Review step decided"
    ),
    AuditAction.REVIEW_STEP_DELEGATED: lambda d: _format_with_key(
        "Review step delegated ({val})", "role", "Review step delegated", d
    ),
    AuditAction.REVIEW_CYCLE_RESUBMITTED: lambda d: _format_with_key(
        "Cycle resubmitted (round {val})", "current_round", "Cycle resubmitted", d
    ),
    AuditAction.REVIEW_RENEWAL_DECIDED: lambda d: _format_with_key(
        "Renewal decision recorded ({val})", "decision", "Renewal decision recorded", d
    ),
    AuditAction.REVIEW_NOTICE_RECORDED: lambda d: _format_with_key(
        "Notice proof recorded ({val})", "method", "Notice proof recorded", d
    ),
    AuditAction.SUPPLIER_STATUS_CHANGED: _format_supplier_status_changed,
    AuditAction.SUPPLIER_RISK_UPDATED: _format_supplier_risk_updated,
    AuditAction.CONTRACTS_EXPORTED: lambda d: _format_with_key(
        "Contracts exported ({val} rows)", "row_count", "Contracts exported", d
    ),
    AuditAction.RAG_QUERY: lambda d: _format_with_key(
        "Knowledge query ({val} citations)", "result_count", "Knowledge query", d
    ),
    AuditAction.MCP_ACTION_CONFIRMED: lambda d: _format_with_key(
        "MCP action confirmed ({val})", "tool", "MCP action confirmed", d
    ),
    AuditAction.ASSISTANT_TURN: lambda d: _format_with_key(
        "Assistant turn ({val})", "tool", "Assistant turn", d
    ),
}


def format_activity_label(event: AuditEvent) -> str:
    """Format a concise human-readable label for the contract activity feed."""
    if event.action in _STATIC_ACTIVITY_LABELS:
        return _STATIC_ACTIVITY_LABELS[event.action]
    formatter = _ACTIVITY_FORMATTERS.get(event.action)
    if formatter is not None:
        return formatter(event.details or {})
    return event.action.value

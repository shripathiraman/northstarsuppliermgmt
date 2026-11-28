"""Append-only audit logging and activity-feed label formatting."""

import uuid
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.audit_event import AuditEvent
from app.models.enums import AuditAction


def record_audit_event(
    db: Session,
    *,
    entity_type: str,
    entity_id: uuid.UUID,
    action: AuditAction,
    actor_user_id: uuid.UUID,
    contract_id: uuid.UUID | None = None,
    details: dict[str, Any] | None = None,
) -> AuditEvent:
    """Add an append-only audit_events row to the current transaction."""
    event = AuditEvent(
        entity_type=entity_type,
        entity_id=entity_id,
        contract_id=contract_id,
        action=action,
        actor_user_id=actor_user_id,
        occurred_at=func.clock_timestamp(),
        details=details or {},
    )
    db.add(event)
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


def format_activity_label(event: AuditEvent) -> str:
    """Format a concise human-readable label for the contract activity feed."""
    details = event.details or {}
    if event.action in _STATIC_ACTIVITY_LABELS:
        return _STATIC_ACTIVITY_LABELS[event.action]

    match event.action:
        case AuditAction.CONTRACT_CREATED:
            ref = details.get("contract_ref")
            return f"Contract created ({ref})" if ref else "Contract created"
        case AuditAction.CONTRACT_UPDATED:
            return _format_fields_label("Contract updated", details)
        case AuditAction.VERSION_UPLOADED:
            vno = details.get("version_no")
            vstatus = details.get("version_status")
            prefix = "Approved" if vstatus == "APPROVED" else "Draft"
            return f"{prefix} v{vno} uploaded" if vno is not None else "Version uploaded"
        case AuditAction.APPROVERS_ASSIGNED:
            count = details.get("count")
            return f"Approvers assigned ({count})" if count is not None else "Approvers assigned"
        case AuditAction.DOCUMENT_VIEWED:
            vno = details.get("version_no")
            return f"Document viewed · v{vno}" if vno is not None else "Document viewed"
        case AuditAction.USER_CREATED:
            email = details.get("email")
            return f"User created ({email})" if email else "User created"
        case AuditAction.USER_UPDATED:
            return _format_fields_label("User updated", details)
        case _:
            return event.action.value

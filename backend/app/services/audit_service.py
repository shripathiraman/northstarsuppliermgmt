"""Append-only audit logging and activity-feed label formatting."""

import uuid
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.audit_event import AuditEvent
from app.models.enums import AuditAction
from app.models.user import User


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


def record_permission_denied(
    db: Session,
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
    db.commit()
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
        case AuditAction.PERMISSION_DENIED:
            status_code = details.get("status_code")
            method = details.get("method")
            path = details.get("path")
            if status_code and method and path:
                return f"Failed permission attempt ({status_code} {method} {path})"
            if status_code:
                return f"Failed permission attempt ({status_code})"
            return "Failed permission attempt"
        case _:
            return event.action.value

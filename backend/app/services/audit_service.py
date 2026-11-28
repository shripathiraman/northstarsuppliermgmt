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
}


def format_activity_label(event: AuditEvent) -> str:
    """Format a concise human-readable label for the contract activity feed."""
    if event.action in _STATIC_ACTIVITY_LABELS:
        return _STATIC_ACTIVITY_LABELS[event.action]
    formatter = _ACTIVITY_FORMATTERS.get(event.action)
    if formatter is not None:
        return formatter(event.details or {})
    return event.action.value

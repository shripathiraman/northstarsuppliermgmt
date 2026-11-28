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


def format_activity_label(event: AuditEvent) -> str:
    """Format a concise human-readable label for the contract activity feed."""
    details = event.details or {}
    match event.action:
        case AuditAction.CONTRACT_CREATED:
            ref = details.get("contract_ref")
            return f"Contract created ({ref})" if ref else "Contract created"
        case AuditAction.CONTRACT_UPDATED:
            fields = details.get("changed_fields")
            if isinstance(fields, list) and fields:
                return f"Contract updated ({', '.join(fields)})"
            return "Contract updated"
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
        case AuditAction.SUPPLIER_CREATED:
            return "Supplier created"
        case AuditAction.SUPPLIER_UPDATED:
            return "Supplier updated"
        case AuditAction.LOGIN:
            return "Signed in"
        case _:
            return event.action.value

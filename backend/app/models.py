"""Central ORM model and enum registry (for Alembic metadata discovery and seed scripts)."""

from app.contracts.models import (
    Contract,
    ContractApproval,
    ContractVersion,
    ContractVersionFile,
)
from app.core.audit import AuditEvent
from app.core.concurrency import IdempotencyKey
from app.core.enums import (
    ApprovalStatus,
    ApproverRole,
    AssignableApprovalStatus,
    AuditAction,
    ContractCategory,
    ContractStatus,
    ContractType,
    NoticeMethod,
    RenewalCaseStatus,
    RenewalDecision,
    SupplierStatus,
    UserRole,
    VersionStatus,
)
from app.notifications.models import EmailLog, Notification
from app.renewals.models import RenewalCase, RenewalReview
from app.suppliers.models import Supplier
from app.users.models import User

__all__ = [
    "ApprovalStatus",
    "ApproverRole",
    "AssignableApprovalStatus",
    "AuditAction",
    "AuditEvent",
    "Contract",
    "ContractApproval",
    "ContractCategory",
    "ContractStatus",
    "ContractType",
    "ContractVersion",
    "ContractVersionFile",
    "EmailLog",
    "IdempotencyKey",
    "NoticeMethod",
    "Notification",
    "RenewalCase",
    "RenewalCaseStatus",
    "RenewalDecision",
    "RenewalReview",
    "Supplier",
    "SupplierStatus",
    "User",
    "UserRole",
    "VersionStatus",
]

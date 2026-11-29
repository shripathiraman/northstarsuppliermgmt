"""Domain enumerations shared across ORM models and PostgreSQL enum types."""

from enum import StrEnum


class UserRole(StrEnum):
    PROCUREMENT = "PROCUREMENT"
    LEGAL = "LEGAL"
    FINANCE = "FINANCE"
    SECURITY = "SECURITY"
    BUSINESS_OWNER = "BUSINESS_OWNER"
    ADMIN = "ADMIN"


class ApproverRole(StrEnum):
    PROCUREMENT = "PROCUREMENT"
    LEGAL = "LEGAL"
    FINANCE = "FINANCE"
    SECURITY = "SECURITY"


class SupplierStatus(StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


class ContractType(StrEnum):
    SERVICES = "SERVICES"
    LICENCE = "LICENCE"
    SLA = "SLA"
    SUPPLY = "SUPPLY"
    OTHER = "OTHER"


class ContractCategory(StrEnum):
    """Fixed contract categories (Q13: review rules differ by category)."""

    IT_SERVICES = "IT_SERVICES"
    SOFTWARE = "SOFTWARE"
    CLOUD_HOSTING = "CLOUD_HOSTING"
    FACILITIES = "FACILITIES"
    CONSULTING = "CONSULTING"
    LOGISTICS = "LOGISTICS"
    PRINTING = "PRINTING"
    EQUIPMENT = "EQUIPMENT"
    OTHER = "OTHER"


class ContractStatus(StrEnum):
    DRAFT = "DRAFT"
    IN_REVIEW = "IN_REVIEW"
    APPROVED = "APPROVED"
    SIGNED = "SIGNED"
    ACTIVE = "ACTIVE"
    TERMINATED = "TERMINATED"


class VersionStatus(StrEnum):
    DRAFT = "DRAFT"
    APPROVED = "APPROVED"
    SUPERSEDED = "SUPERSEDED"


class ApprovalStatus(StrEnum):
    PENDING = "PENDING"
    IN_REVIEW = "IN_REVIEW"
    DONE = "DONE"
    RETURNED = "RETURNED"


class AssignableApprovalStatus(StrEnum):
    """Statuses allowed when assigning approvers via PUT /contracts/{id}/approvers."""

    PENDING = "PENDING"
    IN_REVIEW = "IN_REVIEW"


class AuditAction(StrEnum):
    SUPPLIER_CREATED = "SUPPLIER_CREATED"
    SUPPLIER_UPDATED = "SUPPLIER_UPDATED"
    CONTRACT_CREATED = "CONTRACT_CREATED"
    CONTRACT_UPDATED = "CONTRACT_UPDATED"
    VERSION_UPLOADED = "VERSION_UPLOADED"
    APPROVERS_ASSIGNED = "APPROVERS_ASSIGNED"
    DOCUMENT_VIEWED = "DOCUMENT_VIEWED"
    LOGIN = "LOGIN"
    USER_CREATED = "USER_CREATED"
    USER_UPDATED = "USER_UPDATED"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    APPROVAL_DECIDED = "APPROVAL_DECIDED"
    VERSION_APPROVED = "VERSION_APPROVED"
    SIGNED_COPY_UPLOADED = "SIGNED_COPY_UPLOADED"
    REMINDERS_RUN = "REMINDERS_RUN"
    NOTIFICATION_READ = "NOTIFICATION_READ"

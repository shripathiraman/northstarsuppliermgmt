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
    ONBOARDING = "ONBOARDING"
    ACTIVE = "ACTIVE"
    BLOCKED = "BLOCKED"
    INACTIVE = "INACTIVE"


class SupplierRisk(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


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
    RENEWAL_STARTED = "RENEWAL_STARTED"
    RENEWAL_REVIEWERS_ASSIGNED = "RENEWAL_REVIEWERS_ASSIGNED"
    RENEWAL_REVIEW_DECIDED = "RENEWAL_REVIEW_DECIDED"
    RENEWAL_RESUBMITTED = "RENEWAL_RESUBMITTED"
    RENEWAL_RECOMMENDED = "RENEWAL_RECOMMENDED"
    RENEWAL_DECIDED = "RENEWAL_DECIDED"
    RENEWAL_NOTICE_RECORDED = "RENEWAL_NOTICE_RECORDED"
    RENEWAL_ESCALATED = "RENEWAL_ESCALATED"
    RENEWAL_CANCELLED = "RENEWAL_CANCELLED"
    # CC-06 unified review cycle
    REVIEW_CYCLE_CREATED = "REVIEW_CYCLE_CREATED"
    REVIEW_CYCLE_SUBMITTED = "REVIEW_CYCLE_SUBMITTED"
    REVIEW_STEP_DECIDED = "REVIEW_STEP_DECIDED"
    REVIEW_STEP_DELEGATED = "REVIEW_STEP_DELEGATED"
    REVIEW_CYCLE_RESUBMITTED = "REVIEW_CYCLE_RESUBMITTED"
    REVIEW_RENEWAL_DECIDED = "REVIEW_RENEWAL_DECIDED"
    REVIEW_NOTICE_RECORDED = "REVIEW_NOTICE_RECORDED"
    # CC-07 supplier lifecycle, risk, and CSV export
    SUPPLIER_STATUS_CHANGED = "SUPPLIER_STATUS_CHANGED"
    SUPPLIER_RISK_UPDATED = "SUPPLIER_RISK_UPDATED"
    CONTRACTS_EXPORTED = "CONTRACTS_EXPORTED"


class RenewalCaseStatus(StrEnum):
    OPEN = "OPEN"
    IN_REVIEW = "IN_REVIEW"
    DECIDED = "DECIDED"
    CANCELLED = "CANCELLED"


class RenewalDecision(StrEnum):
    RENEW = "RENEW"
    RENEGOTIATE = "RENEGOTIATE"
    TERMINATE = "TERMINATE"


class NoticeMethod(StrEnum):
    EMAIL = "EMAIL"
    LETTER = "LETTER"
    PORTAL = "PORTAL"


# ---------------------------------------------------------------------------
# CC-06 - Unified ReviewCycle enumerations
# ---------------------------------------------------------------------------


class ReviewCyclePurpose(StrEnum):
    """Why this review cycle was opened."""

    INITIAL_APPROVAL = "INITIAL_APPROVAL"
    AMENDMENT = "AMENDMENT"
    RENEWAL = "RENEWAL"


class ReviewCycleStatus(StrEnum):
    """Lifecycle state of a ReviewCycle."""

    OPEN = "OPEN"
    IN_REVIEW = "IN_REVIEW"
    APPROVED = "APPROVED"
    RETURNED = "RETURNED"
    REJECTED = "REJECTED"


class ReviewStepStatus(StrEnum):
    """State of a single sequential review step."""

    PENDING = "PENDING"
    IN_REVIEW = "IN_REVIEW"
    APPROVED = "APPROVED"
    RETURNED = "RETURNED"
    REJECTED = "REJECTED"
    SKIPPED = "SKIPPED"


class ReviewStepDecision(StrEnum):
    """Decision a reviewer can record on their step."""

    APPROVE = "APPROVE"
    RETURN = "RETURN"
    REJECT = "REJECT"


class ReviewDecisionCategory(StrEnum):
    """Category tag required when returning or rejecting a step."""

    PRICING = "PRICING"
    LEGAL_TERMS = "LEGAL_TERMS"
    SECURITY_COMPLIANCE = "SECURITY_COMPLIANCE"
    MISSING_INFORMATION = "MISSING_INFORMATION"
    OTHER = "OTHER"

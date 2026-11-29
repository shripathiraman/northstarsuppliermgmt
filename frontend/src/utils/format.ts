import { isApiError, type UserRole } from "../api";
import type {
  ApproverRole,
  ContractCategory,
  ContractStatus,
  ContractType,
} from "../api/contracts";
import type {
  NoticeMethod,
  RenewalDecision,
  ReviewCyclePurpose,
  ReviewCycleStatus,
  ReviewDecisionCategory,
  ReviewStepDecision,
  ReviewStepStatus,
} from "../api/reviews";

const DATE_FMT = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
});

const DATETIME_FMT = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

export function formatDate(isoDate: string): string {
  const parsed = new Date(`${isoDate}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return isoDate;
  return DATE_FMT.format(parsed);
}

export function formatDateTime(isoTimestamp: string): string {
  const parsed = new Date(isoTimestamp);
  if (Number.isNaN(parsed.getTime())) return isoTimestamp;
  return DATETIME_FMT.format(parsed);
}

export function formatCurrency(
  value: number | null,
  currency: string | null,
): string | null {
  if (value === null || !currency) return null;
  try {
    return new Intl.NumberFormat("en-IE", {
      style: "currency",
      currency,
      maximumFractionDigits: 0,
    }).format(value);
  } catch {
    return `${currency} ${value.toLocaleString()}`;
  }
}

export function formatUserRole(role: UserRole): string {
  const map: Record<UserRole, string> = {
    PROCUREMENT: "Procurement",
    LEGAL: "Legal",
    FINANCE: "Finance",
    SECURITY: "Security",
    BUSINESS_OWNER: "Business owner",
    ADMIN: "Admin",
  };
  return map[role] ?? role;
}

export function formatApproverRole(role: ApproverRole): string {
  const map: Record<ApproverRole, string> = {
    PROCUREMENT: "Procurement",
    LEGAL: "Legal",
    FINANCE: "Finance",
    SECURITY: "Security",
  };
  return map[role] ?? role;
}

export function formatContractStatus(
  status: ContractStatus,
  isExpired: boolean,
): string {
  if (isExpired) return "Expired";
  const map: Record<ContractStatus, string> = {
    DRAFT: "Draft",
    IN_REVIEW: "In review",
    APPROVED: "Approved",
    SIGNED: "Signed",
    ACTIVE: "Active",
    TERMINATED: "Terminated",
  };
  return map[status] ?? status;
}

export function formatContractType(type: ContractType): string {
  const map: Record<ContractType, string> = {
    SERVICES: "Services",
    LICENCE: "Licence",
    SLA: "SLA",
    SUPPLY: "Supply",
    OTHER: "Other",
  };
  return map[type] ?? type;
}

export const CONTRACT_CATEGORY_LABELS: Record<ContractCategory, string> = {
  IT_SERVICES: "IT Services",
  SOFTWARE: "Software",
  CLOUD_HOSTING: "Cloud Hosting",
  FACILITIES: "Facilities",
  CONSULTING: "Consulting",
  LOGISTICS: "Logistics",
  PRINTING: "Printing",
  EQUIPMENT: "Equipment",
  OTHER: "Other",
};

export function formatContractCategory(
  category: ContractCategory | null | undefined,
): string {
  if (!category) return "Not set";
  return CONTRACT_CATEGORY_LABELS[category] ?? category;
}

/** Map a supplier's free-text category to a contract category, or null if it does not match. */
export function categoryFromSupplier(
  supplierCategory: string | null | undefined,
): ContractCategory | null {
  const key = (supplierCategory ?? "").trim().toLowerCase();
  if (!key) return null;
  const match = (Object.keys(CONTRACT_CATEGORY_LABELS) as ContractCategory[]).find(
    (code) => CONTRACT_CATEGORY_LABELS[code].toLowerCase() === key,
  );
  return match ?? null;
}

export function formatCyclePurpose(purpose: ReviewCyclePurpose): string {
  const map: Record<ReviewCyclePurpose, string> = {
    INITIAL_APPROVAL: "Initial approval",
    AMENDMENT: "Amendment",
    RENEWAL: "Renewal",
  };
  return map[purpose] ?? purpose;
}

export function formatCycleStatus(status: ReviewCycleStatus): string {
  const map: Record<ReviewCycleStatus, string> = {
    OPEN: "Open",
    IN_REVIEW: "In review",
    APPROVED: "Approved",
    RETURNED: "Returned",
    REJECTED: "Rejected",
  };
  return map[status] ?? status;
}

export function formatStepStatus(status: ReviewStepStatus): string {
  const map: Record<ReviewStepStatus, string> = {
    PENDING: "Pending",
    IN_REVIEW: "In review",
    APPROVED: "Approved",
    RETURNED: "Returned",
    REJECTED: "Rejected",
    SKIPPED: "Skipped",
  };
  return map[status] ?? status;
}

export function formatStepDecision(decision: ReviewStepDecision): string {
  const map: Record<ReviewStepDecision, string> = {
    APPROVE: "Approved",
    RETURN: "Returned",
    REJECT: "Rejected",
  };
  return map[decision] ?? decision;
}

export function formatDecisionCategory(cat: ReviewDecisionCategory): string {
  const map: Record<ReviewDecisionCategory, string> = {
    PRICING: "Pricing",
    LEGAL_TERMS: "Legal terms",
    SECURITY_COMPLIANCE: "Security & compliance",
    MISSING_INFORMATION: "Missing information",
    OTHER: "Other",
  };
  return map[cat] ?? cat;
}

export function formatRenewalDecision(dec: RenewalDecision): string {
  const map: Record<RenewalDecision, string> = {
    RENEW: "Renew",
    RENEGOTIATE: "Renegotiate",
    TERMINATE: "Terminate",
  };
  return map[dec] ?? dec;
}

export function formatNoticeMethod(method: NoticeMethod): string {
  const map: Record<NoticeMethod, string> = {
    EMAIL: "Email",
    REGISTERED_LETTER: "Registered letter",
    PORTAL: "Supplier portal",
    OTHER: "Other",
  };
  return map[method] ?? method;
}

export function getInitials(fullName: string): string {
  return fullName
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

export function formatApiError(err: unknown, fallback: string): string {
  if (isApiError(err)) {
    if (err.details.length === 1 && err.details[0].issue === err.message) {
      return err.message;
    }
    const details =
      err.details.length > 0
        ? ` (${err.details.map((d) => `${d.field}: ${d.issue}`).join("; ")})`
        : "";
    return `${err.message}${details}`;
  }
  if (err instanceof TypeError) {
    return "Unable to reach the server. Check that the backend API is running and try again.";
  }
  return fallback;
}

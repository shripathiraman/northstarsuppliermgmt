import type { ApproverRole, AssignableApprovalStatus, ContractDetail } from "../../../api";
import { CONTRACT_CATEGORY_LABELS } from "../../../utils/format";
import type { SearchableSelectOption } from "../../common/SearchableSelect";

export const CONTRACT_TYPE_OPTIONS: readonly SearchableSelectOption[] = [
  { value: "SERVICES", label: "Services" },
  { value: "LICENCE", label: "Licence" },
  { value: "SLA", label: "SLA" },
  { value: "SUPPLY", label: "Supply" },
  { value: "OTHER", label: "Other" },
];

export const CONTRACT_CATEGORY_OPTIONS: readonly SearchableSelectOption[] = (
  Object.entries(CONTRACT_CATEGORY_LABELS) as [string, string][]
).map(([value, label]) => ({ value, label }));

/** Optional source document link (e.g. SharePoint): https only, no spaces. */
export function validateSourceReference(raw: string): string | null {
  const value = raw.trim();
  if (!value) return null;
  if (value.length > 500) return "Legacy location must be 500 characters or fewer.";
  if (!/^https:\/\/\S+$/.test(value)) {
    return "Legacy location must be an https:// link without spaces.";
  }
  return null;
}

export const CONTRACT_STATUS_OPTIONS: readonly SearchableSelectOption[] = [
  { value: "DRAFT", label: "Draft" },
  { value: "IN_REVIEW", label: "In review" },
];

export const VERSION_STATUS_OPTIONS: readonly SearchableSelectOption[] = [
  { value: "DRAFT", label: "DRAFT (Working draft)" },
];

export const APPROVER_ROLE_OPTIONS: readonly SearchableSelectOption[] = [
  { value: "PROCUREMENT", label: "Procurement" },
  { value: "LEGAL", label: "Legal" },
  { value: "FINANCE", label: "Finance" },
  { value: "SECURITY", label: "Security" },
];

export const APPROVER_STATUS_OPTIONS: readonly SearchableSelectOption[] = [
  { value: "PENDING", label: "Pending" },
  { value: "IN_REVIEW", label: "In review" },
];

export interface CreateContractWizardProps {
  onCancel: () => void;
  onComplete: (contractId: string) => void;
  canSetConfidential?: boolean;
  /** Resume an unfinished contract: opens at the first missing step (document, then approvers). */
  resumeContract?: ContractDetail | null;
}

export type Step = 1 | 2 | 3;

export interface ApproverRowDraft {
  key: string;
  approver_role: ApproverRole;
  approver_user_id: string;
  status: AssignableApprovalStatus;
  due_date: string;
}

export const MAX_UPLOAD_BYTES = 20 * 1024 * 1024;

export function calculateNoticeDeadline(
  startDate: string,
  expiryDate: string,
  noticeDays: number,
): { deadline: string | null; error: string | null; dateRangeError: string | null } {
  if (!startDate || !expiryDate) {
    return { deadline: null, error: null, dateRangeError: null };
  }
  const start = new Date(`${startDate}T00:00:00Z`);
  const expiry = new Date(`${expiryDate}T00:00:00Z`);
  if (Number.isNaN(start.getTime()) || Number.isNaN(expiry.getTime())) {
    return { deadline: null, error: null, dateRangeError: null };
  }
  if (expiry <= start) {
    const msg = "Expiry date must be after start date.";
    return {
      deadline: null,
      error: msg,
      dateRangeError: msg,
    };
  }
  if (!Number.isFinite(noticeDays) || noticeDays < 0 || noticeDays > 730) {
    return {
      deadline: null,
      error: "Notice period must be between 0 and 730 days.",
      dateRangeError: null,
    };
  }
  const notice = new Date(expiry.getTime() - noticeDays * 86400000);
  if (notice < start) {
    return {
      deadline: null,
      error: "Calculated notice deadline cannot be before start date.",
      dateRangeError: null,
    };
  }
  return { deadline: notice.toISOString().slice(0, 10), error: null, dateRangeError: null };
}

export const LOCKED_AFTER_APPROVAL_STATUSES = ["APPROVED", "SIGNED", "ACTIVE", "TERMINATED"] as const;

/** Fields that reset completed reviews when changed while DRAFT / IN_REVIEW (decision A). */
export const REVIEW_RESET_FIELDS = [
  "start_date",
  "effective_date",
  "expiry_date",
  "notice_period_days",
  "value",
  "currency",
] as const;

/** Same client-side checks as wizard step 2: PDF/DOCX, not empty, max 20 MB. */
export function validateUploadFile(file: File): string | null {
  const lowerName = file.name.toLowerCase();
  const allowedMime =
    file.type === "application/pdf" ||
    file.type === "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
  const allowedExt = lowerName.endsWith(".pdf") || lowerName.endsWith(".docx");
  if (!allowedExt && !allowedMime) return "Only PDF or DOCX files are supported.";
  if (file.size === 0) return "Selected file is empty (0 bytes).";
  if (file.size > MAX_UPLOAD_BYTES) return "File exceeds the 20 MB maximum limit.";
  return null;
}

import type { UserSummary } from "./auth";
import {
  apiFetch,
  apiFetchBlob,
  createIdempotencyKey,
  withRequestConcurrency,
  type FileStreamResult,
} from "./client";

export type Bucket = "DUE_SOON" | "AT_RISK" | "EXPIRED" | null;
export type BucketFilter = "DUE_SOON" | "AWAITING_ME" | "AT_RISK";
export type ContractStatus =
  | "DRAFT"
  | "IN_REVIEW"
  | "APPROVED"
  | "SIGNED"
  | "ACTIVE"
  | "TERMINATED";
export type ContractType = "SERVICES" | "LICENCE" | "SLA" | "SUPPLY" | "OTHER";
export type ContractCategory =
  | "IT_SERVICES"
  | "SOFTWARE"
  | "CLOUD_HOSTING"
  | "FACILITIES"
  | "CONSULTING"
  | "LOGISTICS"
  | "PRINTING"
  | "EQUIPMENT"
  | "OTHER";
export type VersionStatus = "DRAFT" | "APPROVED" | "SUPERSEDED";
export type ApproverRole = "PROCUREMENT" | "LEGAL" | "FINANCE" | "SECURITY";
export type ApprovalStatus = "PENDING" | "IN_REVIEW" | "DONE" | "RETURNED";
export type AssignableApprovalStatus = "PENDING" | "IN_REVIEW";
export type SupplierStatus = "ACTIVE" | "INACTIVE";

export interface Supplier {
  id: string;
  supplier_code: string;
  name: string;
  country: string;
  category: string;
  erp_reference: string | null;
  contact_name: string | null;
  contact_email: string | null;
  status: SupplierStatus;
  /** False for suppliers entered manually without an ERP reference (shown as Unverified). */
  erp_verified?: boolean;
  version?: number;
  created_at: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  page: number;
  size: number;
  total: number;
}

export interface WorkspaceSummary {
  as_of: string;
  due_soon: number;
  awaiting_me: number;
  at_risk: number;
}

export interface ContractListItem {
  id: string;
  contract_ref: string;
  title: string;
  supplier_name: string;
  notice_deadline: string;
  days_to_notice: number;
  bucket: Bucket;
  awaiting_me: boolean;
  status: ContractStatus;
  confidential?: boolean;
  /** DRAFT / IN_REVIEW contract that has no document or no approvers yet. */
  setup_incomplete?: boolean;
}

export interface NextAction {
  text: string;
  owner: UserSummary | null;
  due_date: string | null;
}

export interface ContractVersion {
  id: string;
  version_no: number;
  version_status: VersionStatus;
  is_signed?: boolean;
  file_name: string;
  mime_type: string;
  size_bytes: number;
  sha256: string;
  note: string | null;
  uploaded_by: UserSummary;
  uploaded_at: string;
}

export interface Approval {
  id: string;
  approver_user_id: string;
  approver_role: ApproverRole;
  sequence: number;
  status: ApprovalStatus;
  due_date: string | null;
  is_overdue?: boolean;
  approver: UserSummary;
}

export interface ContractDetail extends ContractListItem {
  supplier: Supplier;
  owner: UserSummary;
  contract_type: ContractType;
  start_date: string;
  effective_date?: string | null;
  expiry_date: string;
  notice_period_days: number;
  is_expired: boolean;
  value: number | null;
  currency: string | null;
  next_action: NextAction | null;
  current_version: ContractVersion | null;
  latest_version?: ContractVersion | null;
  current_version_is_approved: boolean;
  has_signed_copy?: boolean;
  signed_version?: ContractVersion | null;
  approvals: Approval[];
  category?: ContractCategory | null;
  source_reference?: string | null;
  version?: number;
}

export interface ActivityEvent {
  id: string;
  action: string;
  label: string;
  actor: UserSummary;
  occurred_at: string;
}

export interface ContractsListParams {
  q?: string;
  bucket?: BucketFilter | null;
  page?: number;
  size?: number;
}

export function fetchWorkspaceSummary(): Promise<WorkspaceSummary> {
  return apiFetch<WorkspaceSummary>("/workspace/summary");
}

export function fetchContracts(
  params: ContractsListParams = {},
): Promise<PaginatedResponse<ContractListItem>> {
  const search = new URLSearchParams();
  if (params.q && params.q.trim().length >= 2) {
    search.set("q", params.q.trim());
  }
  if (params.bucket) {
    search.set("bucket", params.bucket);
  }
  if (params.page !== undefined) {
    search.set("page", String(params.page));
  }
  if (params.size !== undefined) {
    search.set("size", String(params.size));
  }
  const qs = search.toString();
  return apiFetch<PaginatedResponse<ContractListItem>>(
    `/contracts${qs ? `?${qs}` : ""}`,
  );
}

export function fetchContractDetail(contractId: string): Promise<ContractDetail> {
  return apiFetch<ContractDetail>(`/contracts/${contractId}`);
}

export function fetchContractActivity(
  contractId: string,
  limit = 10,
): Promise<ActivityEvent[]> {
  return apiFetch<ActivityEvent[]>(
    `/contracts/${contractId}/activity?limit=${limit}`,
  );
}

export function fetchContractVersions(
  contractId: string,
): Promise<ContractVersion[]> {
  return apiFetch<ContractVersion[]>(`/contracts/${contractId}/versions`);
}

export function fetchVersionFile(
  contractId: string,
  versionId: string,
): Promise<FileStreamResult> {
  return apiFetchBlob(`/contracts/${contractId}/versions/${versionId}/file`);
}

export interface ContractCreateRequest {
  title: string;
  supplier_id: string;
  owner_user_id: string;
  contract_type: ContractType;
  status?: ContractStatus;
  start_date: string;
  effective_date?: string;
  expiry_date: string;
  notice_period_days: number;
  value?: number;
  currency?: string;
  next_action_text?: string;
  next_action_owner_id?: string;
  next_action_due?: string;
  category: ContractCategory;
  source_reference?: string;
  confidential?: boolean;
  duplicate_acknowledged?: boolean;
}

export interface ApprovalInput {
  approver_user_id: string;
  approver_role: ApproverRole;
  sequence?: number;
  status: AssignableApprovalStatus;
  due_date?: string;
}

export function createContract(
  payload: ContractCreateRequest,
): Promise<ContractDetail> {
  return apiFetch<ContractDetail>("/contracts", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/** Partial update; send only the fields that changed. Nullable fields accept null to clear. */
export interface ContractUpdateRequest {
  title?: string;
  owner_user_id?: string;
  contract_type?: ContractType;
  start_date?: string;
  effective_date?: string | null;
  expiry_date?: string;
  notice_period_days?: number;
  value?: number | null;
  currency?: string | null;
  next_action_text?: string | null;
  next_action_owner_id?: string | null;
  next_action_due?: string | null;
  category?: ContractCategory;
  source_reference?: string | null;
  confidential?: boolean;
}

export function updateContract(
  contractId: string,
  changes: ContractUpdateRequest,
): Promise<ContractDetail> {
  return apiFetch<ContractDetail>(`/contracts/${contractId}`, {
    method: "PATCH",
    body: JSON.stringify(changes),
  });
}

export function submitContractForReview(
  contractId: string,
  ifMatch?: number,
): Promise<ContractDetail> {
  return withRequestConcurrency(
    { ifMatch, idempotencyKey: createIdempotencyKey() },
    () =>
      apiFetch<ContractDetail>(`/contracts/${contractId}/submit`, {
        method: "POST",
      }),
  );
}

export function uploadContractVersion(
  contractId: string,
  params: {
    file: File;
    version_status?: "DRAFT";
    is_signed?: boolean;
    note?: string;
  },
): Promise<ContractVersion> {
  const formData = new FormData();
  formData.append("file", params.file);
  formData.append("version_status", params.version_status ?? "DRAFT");
  if (params.is_signed) {
    formData.append("is_signed", "true");
  }
  if (params.note && params.note.trim()) {
    formData.append("note", params.note.trim());
  }
  return apiFetch<ContractVersion>(`/contracts/${contractId}/versions`, {
    method: "POST",
    body: formData,
  });
}

export function submitApprovalDecision(
  contractId: string,
  decision: "DONE" | "RETURNED",
  note?: string,
  expectedVersionId?: string,
  ifMatch?: number,
): Promise<Approval[]> {
  return withRequestConcurrency(
    { ifMatch, idempotencyKey: createIdempotencyKey() },
    () =>
    apiFetch<Approval[]>(`/contracts/${contractId}/approvers/decision`, {
      method: "POST",
      body: JSON.stringify({
        decision,
        note: note?.trim() || undefined,
        expected_version_id: expectedVersionId,
      }),
    }),
  );
}

export interface DuplicateCandidate {
  id: string;
  contract_ref: string;
  title: string;
  contract_type: ContractType;
  status: ContractStatus;
  expiry_date: string;
}

/** Warn-only check: open, visible contracts with the same supplier and same type or a similar title. */
export function fetchDuplicateCandidates(params: {
  supplierId: string;
  contractType?: string;
  title?: string;
}): Promise<DuplicateCandidate[]> {
  const qs = new URLSearchParams({ supplier_id: params.supplierId });
  if (params.contractType) qs.set("contract_type", params.contractType);
  if (params.title && params.title.trim().length >= 3) qs.set("title", params.title.trim());
  return apiFetch<DuplicateCandidate[]>(`/contracts/duplicate-check?${qs.toString()}`);
}

export function replaceContractApprovers(
  contractId: string,
  approvers: ApprovalInput[],
): Promise<Approval[]> {
  return apiFetch<Approval[]>(`/contracts/${contractId}/approvers`, {
    method: "PUT",
    body: JSON.stringify({ approvers }),
  });
}

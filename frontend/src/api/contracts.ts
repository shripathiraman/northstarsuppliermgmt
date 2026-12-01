import type { UserSummary } from "./auth";
import {
  apiFetch,
  apiFetchBlob,
  type FileStreamResult,
} from "./client";
import type { ReviewCycle } from "./reviews";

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
export type SupplierStatus = "ONBOARDING" | "ACTIVE" | "BLOCKED" | "INACTIVE";
export type SupplierRisk = "LOW" | "MEDIUM" | "HIGH";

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
  risk_rating?: SupplierRisk | null;
  risk_note?: string | null;
  status_reason?: string | null;
  status_changed_at?: string | null;
  visible_contract_count?: number;
  compliance_expired?: boolean;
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
  extraction_status?: "PENDING" | "EXTRACTED" | "NO_TEXT" | "FAILED";
  extraction_error?: string | null;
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
  uplift?: string | null;
  auto_renewal?: boolean;
  next_action: NextAction | null;
  current_version: ContractVersion | null;
  latest_version?: ContractVersion | null;
  current_version_is_approved: boolean;
  has_signed_copy?: boolean;
  signed_version?: ContractVersion | null;
  current_cycle: ReviewCycle | null;
  review_cycles: ReviewCycle[];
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
  status?: ContractStatus[];
  category?: ContractCategory[];
  supplier_id?: string;
  owner_id?: string;
  mine?: boolean;
  value_min?: string;
  value_max?: string;
  sort?: string;
  order?: "asc" | "desc";
  page?: number;
  size?: number;
}

function buildContractsQueryString(params: ContractsListParams = {}): string {
  const search = new URLSearchParams();
  if (params.q && params.q.trim().length >= 2) {
    search.set("q", params.q.trim());
  }
  if (params.bucket) {
    search.set("bucket", params.bucket);
  }
  if (params.status) {
    for (const st of params.status) search.append("status", st);
  }
  if (params.category) {
    for (const cat of params.category) search.append("category", cat);
  }
  if (params.supplier_id) search.set("supplier_id", params.supplier_id);
  if (params.owner_id) search.set("owner_id", params.owner_id);
  if (params.mine) search.set("mine", "true");
  if (params.value_min !== undefined && params.value_min !== "") {
    search.set("value_min", params.value_min);
  }
  if (params.value_max !== undefined && params.value_max !== "") {
    search.set("value_max", params.value_max);
  }
  if (params.sort) search.set("sort", params.sort);
  if (params.order) search.set("order", params.order);
  if (params.page !== undefined) {
    search.set("page", String(params.page));
  }
  if (params.size !== undefined) {
    search.set("size", String(params.size));
  }
  return search.toString();
}

export function fetchWorkspaceSummary(): Promise<WorkspaceSummary> {
  return apiFetch<WorkspaceSummary>("/workspace/summary");
}

export function fetchContracts(
  params: ContractsListParams = {},
): Promise<PaginatedResponse<ContractListItem>> {
  const qs = buildContractsQueryString(params);
  return apiFetch<PaginatedResponse<ContractListItem>>(
    `/contracts${qs ? `?${qs}` : ""}`,
  );
}

export function exportContractsCsv(
  params: ContractsListParams = {},
): Promise<FileStreamResult> {
  const qs = buildContractsQueryString({
    ...params,
    page: undefined,
    size: undefined,
  });
  return apiFetchBlob(`/contracts/export.csv${qs ? `?${qs}` : ""}`);
}

export interface AmendmentFieldChange {
  field: string;
  from: string | null;
  to: string | null;
}

export interface AmendmentApprover {
  user: UserSummary;
  role: string;
  decided_at: string | null;
}

export interface AmendmentRegisterItem {
  cycle_id: string;
  approved_at: string | null;
  version_no: number | null;
  change_summary: string | null;
  changed_fields: AmendmentFieldChange[];
  requested_by: UserSummary;
  approvers: AmendmentApprover[];
}

export function fetchContractAmendments(
  contractId: string,
): Promise<AmendmentRegisterItem[]> {
  return apiFetch<AmendmentRegisterItem[]>(`/contracts/${contractId}/amendments`);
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
  uplift?: string | null;
  auto_renewal?: boolean;
  category: ContractCategory;
  source_reference?: string;
  confidential?: boolean;
  duplicate_acknowledged?: boolean;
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
  uplift?: string | null;
  auto_renewal?: boolean;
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

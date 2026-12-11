import { apiFetch } from "./client";
import type {
  ActivityEvent,
  ContractListItem,
  PaginatedResponse,
  Supplier,
  SupplierRisk,
  SupplierStatus,
} from "./contracts";

export interface SupplierCreateRequest {
  name: string;
  country: string;
  category: string;
  erp_reference?: string;
  contact_name?: string;
  contact_email?: string;
}

export interface SupplierUpdateRequest {
  name?: string;
  country?: string;
  category?: string;
  erp_reference?: string | null;
  contact_name?: string | null;
  contact_email?: string | null;
  status?: SupplierStatus;
  risk_rating?: SupplierRisk | null;
  risk_note?: string | null;
}

export interface SupplierStatusChangeRequest {
  status: SupplierStatus;
  reason?: string | null;
}

export interface SuppliersListParams {
  q?: string;
  status?: SupplierStatus;
  risk?: SupplierRisk;
  page?: number;
  size?: number;
}

export interface CurrencyTotal {
  currency: string;
  total: string | number;
}

export interface SupplierOverviewTotals {
  visible_contract_count: number;
  value_by_currency: CurrencyTotal[];
  next_notice_deadline: string | null;
  renewals_due_90d: number;
  open_review_cycles: number;
}

export interface ComplianceDocument {
  id: string;
  title: string;
  doc_type: string;
  expiry_date: string;
  days_remaining: number;
}

export interface SupplierCompliance {
  expired: ComplianceDocument[];
  expiring_60d: ComplianceDocument[];
}

export interface SupplierOverview {
  supplier: Supplier;
  contracts: ContractListItem[];
  totals: SupplierOverviewTotals;
  compliance_expired?: boolean;
  compliance?: SupplierCompliance;
}

export function fetchSuppliers(
  params: SuppliersListParams = {},
): Promise<PaginatedResponse<Supplier>> {
  const search = new URLSearchParams();
  if (params.q && params.q.trim()) {
    search.set("q", params.q.trim());
  }
  if (params.status) {
    search.set("status", params.status);
  }
  if (params.risk) {
    search.set("risk", params.risk);
  }
  if (params.page !== undefined) {
    search.set("page", String(params.page));
  }
  if (params.size !== undefined) {
    search.set("size", String(params.size));
  }
  const qs = search.toString();
  return apiFetch<PaginatedResponse<Supplier>>(
    `/suppliers${qs ? `?${qs}` : ""}`,
  );
}

export function createSupplier(
  payload: SupplierCreateRequest,
): Promise<Supplier> {
  return apiFetch<Supplier>("/suppliers", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateSupplier(
  supplierId: string,
  payload: SupplierUpdateRequest,
): Promise<Supplier> {
  return apiFetch<Supplier>(`/suppliers/${supplierId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function changeSupplierStatus(
  supplierId: string,
  payload: SupplierStatusChangeRequest,
): Promise<Supplier> {
  return apiFetch<Supplier>(`/suppliers/${supplierId}/status`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchSupplierOverview(
  supplierId: string,
): Promise<SupplierOverview> {
  return apiFetch<SupplierOverview>(`/suppliers/${supplierId}/overview`);
}

export function fetchSupplierActivity(
  supplierId: string,
  page = 1,
  size = 25,
): Promise<PaginatedResponse<ActivityEvent>> {
  return apiFetch<PaginatedResponse<ActivityEvent>>(
    `/suppliers/${supplierId}/activity?page=${page}&size=${size}`,
  );
}

/** A supplier record from the simulated ERP supplier master. */
export interface ErpSupplier {
  erp_reference: string;
  name: string;
  country: string;
  category: string;
  contact_name: string | null;
  contact_email: string | null;
  already_registered: boolean;
  supplier_code: string | null;
}

export function searchErpSuppliers(q: string): Promise<ErpSupplier[]> {
  return apiFetch<ErpSupplier[]>(`/erp/suppliers?q=${encodeURIComponent(q.trim())}`);
}

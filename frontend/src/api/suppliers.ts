import { apiFetch } from "./client";
import type { PaginatedResponse, Supplier, SupplierStatus } from "./contracts";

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
}

export interface SuppliersListParams {
  q?: string;
  status?: SupplierStatus;
  page?: number;
  size?: number;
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

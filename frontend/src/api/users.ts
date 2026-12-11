import { apiFetch } from "./client";
import type { UserRole, UserSummary } from "./auth";
import type { PaginatedResponse } from "./contracts";

export interface AdminUser extends UserSummary {
  active: boolean;
  version?: number;
  created_at: string;
  updated_at: string;
}

export interface AdminUsersListParams {
  q?: string;
  role?: UserRole;
  active?: boolean;
  page?: number;
  size?: number;
}

export interface AdminUserCreateRequest {
  full_name: string;
  email: string;
  role: UserRole;
  department?: string;
  password: string;
  active?: boolean;
}

export interface AdminUserUpdateRequest {
  full_name?: string;
  email?: string;
  role?: UserRole;
  department?: string | null;
  password?: string;
  active?: boolean;
}

export function fetchAdminUsers(
  params: AdminUsersListParams = {},
): Promise<PaginatedResponse<AdminUser>> {
  const search = new URLSearchParams();
  if (params.q && params.q.trim()) {
    search.set("q", params.q.trim());
  }
  if (params.role) {
    search.set("role", params.role);
  }
  if (params.active !== undefined) {
    search.set("active", String(params.active));
  }
  if (params.page !== undefined) {
    search.set("page", String(params.page));
  }
  if (params.size !== undefined) {
    search.set("size", String(params.size));
  }
  const qs = search.toString();
  return apiFetch<PaginatedResponse<AdminUser>>(
    `/admin/users${qs ? `?${qs}` : ""}`,
  );
}

export function createAdminUser(
  payload: AdminUserCreateRequest,
): Promise<AdminUser> {
  return apiFetch<AdminUser>("/admin/users", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateAdminUser(
  userId: string,
  payload: AdminUserUpdateRequest,
): Promise<AdminUser> {
  return apiFetch<AdminUser>(`/admin/users/${userId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

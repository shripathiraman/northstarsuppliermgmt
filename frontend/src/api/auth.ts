import { apiFetch, setAccessToken } from "./client";

export type UserRole =
  | "PROCUREMENT"
  | "LEGAL"
  | "FINANCE"
  | "SECURITY"
  | "BUSINESS_OWNER"
  | "ADMIN";

export interface UserSummary {
  id: string;
  full_name: string;
  email: string;
  role: UserRole;
  department: string | null;
}

/** Picker entry from `GET /users/lookup` (no email, CC-15). */
export type UserLookup = Pick<UserSummary, "id" | "full_name" | "role" | "department">;

export interface LoginRequest {
  email: string;
  password: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: UserSummary;
}

export async function login(payload: LoginRequest): Promise<LoginResponse> {
  const data = await apiFetch<LoginResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
    skipAuth: true,
  });
  setAccessToken(data.access_token);
  return data;
}

export function logout(): void {
  setAccessToken(null);
}

export function fetchMe(): Promise<UserSummary> {
  return apiFetch<UserSummary>("/auth/me");
}

export function fetchUserLookup(role?: UserRole): Promise<UserLookup[]> {
  const query = role ? `?role=${encodeURIComponent(role)}` : "";
  return apiFetch<UserLookup[]>(`/users/lookup${query}`);
}

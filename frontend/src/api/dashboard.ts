import { apiFetch } from "./client";
import type { ContractStatus } from "./contracts";

/** CC-12: reason a contract is listed in Needs action (most urgent wins). */
export type NeedsActionReason = "AT_RISK" | "AWAITING_ME" | "DUE_SOON";

/** Live value for one currency (SIGNED/ACTIVE, not expired). Amount is a decimal string. */
export interface LiveValueEntry {
  currency: string;
  amount: string;
  contracts: number;
}

export interface DashboardKpis {
  live_value: LiveValueEntry[];
  live_without_value: number;
  active_contracts: number;
  notice_90_days: number;
  at_risk: number;
  awaiting_me: number;
  open_review_cycles: number;
}

export interface NeedsActionItem {
  contract_id: string;
  contract_ref: string;
  title: string;
  supplier_name: string;
  owner_name: string;
  status: ContractStatus;
  notice_deadline: string;
  days_to_notice: number;
  reason: NeedsActionReason;
}

/** Response of GET /api/v1/dashboard/summary (CC-12 §4.1). */
export interface DashboardSummary {
  as_of: string;
  kpis: DashboardKpis;
  needs_action: NeedsActionItem[];
  needs_action_total: number;
}

/** CC-12: Portfolio overview for the signed-in user's visible contracts (read-only). */
export function getDashboardSummary(): Promise<DashboardSummary> {
  return apiFetch<DashboardSummary>("/dashboard/summary");
}

import { apiFetch, createIdempotencyKey, withRequestConcurrency } from "./client";
import type { ApprovalStatus, ApproverRole } from "./contracts";

export type RenewalCaseStatus = "OPEN" | "IN_REVIEW" | "DECIDED" | "CANCELLED";
export type RenewalDecision = "RENEW" | "RENEGOTIATE" | "TERMINATE";
export type NoticeMethod = "EMAIL" | "LETTER" | "PORTAL";

export interface RenewalReview {
  id: string;
  renewal_case_id: string;
  reviewer_user_id: string;
  reviewer_role: ApproverRole;
  sequence: number;
  status: ApprovalStatus;
  decision_reason: string | null;
  contract_version_id: string | null;
  decided_at: string | null;
  due_date?: string | null;
  is_overdue?: boolean;
}

export interface RenewalCase {
  id: string;
  contract_id: string;
  status: RenewalCaseStatus;
  started_by: string;
  started_at: string;
  reason: string;
  recommendation: RenewalDecision | null;
  recommendation_reason: string | null;
  recommended_by: string | null;
  recommended_at: string | null;
  decision: RenewalDecision | null;
  decision_reason: string | null;
  decided_by: string | null;
  decided_at: string | null;
  new_expiry_date: string | null;
  new_notice_period_days: number | null;
  notice_sent_at: string | null;
  notice_method: NoticeMethod | null;
  notice_reference: string | null;
  notice_on_time: boolean | null;
  resubmit_note?: string | null;
  proposed_value?: number | null;
  proposed_currency?: string | null;
  proposed_expiry_date?: string | null;
  proposed_notice_period_days?: number | null;
  returned_at_version_no?: number | null;
  resubmit_count?: number;
  last_return_reasons?: Array<{
    reviewer_user_id?: string | null;
    reviewer_role?: string | null;
    reason?: string | null;
  }> | null;
  version: number;
  created_at: string;
  updated_at: string;
  reviews: RenewalReview[];
}

export interface DueRenewalItem {
  contract_id: string;
  contract_ref: string;
  title: string;
  supplier_name: string;
  status: string;
  expiry_date: string;
  notice_deadline: string;
  days_to_notice: number;
  renewal_state: "none" | "open" | "decided";
  renewal_case_id: string | null;
}

export function fetchContractRenewals(contractId: string): Promise<RenewalCase[]> {
  return apiFetch<RenewalCase[]>(`/contracts/${contractId}/renewals`);
}

export function fetchRenewalCase(renewalId: string): Promise<RenewalCase> {
  return apiFetch<RenewalCase>(`/renewals/${renewalId}`);
}

export function startRenewal(
  contractId: string,
  reason: string,
  ifMatch: number,
): Promise<RenewalCase> {
  return withRequestConcurrency({ ifMatch, idempotencyKey: createIdempotencyKey() }, () =>
    apiFetch<RenewalCase>(`/contracts/${contractId}/renewals`, {
      method: "POST",
      body: JSON.stringify({ reason: reason.trim() }),
    }),
  );
}

export function assignRenewalReviewers(
  renewalId: string,
  reviewers: Array<{ user_id: string; role: ApproverRole; sequence?: number; due_date?: string }>,
  ifMatch: number,
): Promise<RenewalCase> {
  return withRequestConcurrency({ ifMatch, idempotencyKey: createIdempotencyKey() }, () =>
    apiFetch<RenewalCase>(`/renewals/${renewalId}/reviewers`, {
      method: "PUT",
      body: JSON.stringify({ reviewers }),
    }),
  );
}

export function submitRenewalReviewDecision(
  renewalId: string,
  payload: {
    decision: "DONE" | "RETURNED";
    reason?: string;
    expected_version_id: string;
  },
  ifMatch: number,
): Promise<RenewalCase> {
  return withRequestConcurrency({ ifMatch, idempotencyKey: createIdempotencyKey() }, () =>
    apiFetch<RenewalCase>(`/renewals/${renewalId}/reviews/decision`, {
      method: "POST",
      body: JSON.stringify({
        decision: payload.decision,
        reason: payload.reason?.trim() || undefined,
        expected_version_id: payload.expected_version_id,
      }),
    }),
  );
}

export interface ResubmitRenewalPayload {
  note: string;
  proposed_value?: number | null;
  proposed_currency?: string | null;
  proposed_expiry_date?: string | null;
  proposed_notice_period_days?: number | null;
}

export function resubmitRenewal(
  renewalId: string,
  payload: ResubmitRenewalPayload,
  ifMatch: number,
): Promise<RenewalCase> {
  return withRequestConcurrency({ ifMatch, idempotencyKey: createIdempotencyKey() }, () =>
    apiFetch<RenewalCase>(`/renewals/${renewalId}/resubmit`, {
      method: "POST",
      body: JSON.stringify({
        note: payload.note.trim(),
        proposed_value: payload.proposed_value ?? undefined,
        proposed_currency: payload.proposed_currency?.trim().toUpperCase() || undefined,
        proposed_expiry_date: payload.proposed_expiry_date || undefined,
        proposed_notice_period_days: payload.proposed_notice_period_days ?? undefined,
      }),
    }),
  );
}

export function submitRenewalRecommendation(
  renewalId: string,
  payload: { recommendation: RenewalDecision; reason: string },
  ifMatch: number,
): Promise<RenewalCase> {
  return withRequestConcurrency({ ifMatch, idempotencyKey: createIdempotencyKey() }, () =>
    apiFetch<RenewalCase>(`/renewals/${renewalId}/recommendation`, {
      method: "POST",
      body: JSON.stringify({
        recommendation: payload.recommendation,
        reason: payload.reason.trim(),
      }),
    }),
  );
}

export function submitRenewalDecision(
  renewalId: string,
  payload: {
    decision: RenewalDecision;
    reason: string;
    new_expiry_date?: string;
    new_notice_period_days?: number;
  },
  ifMatch: number,
): Promise<RenewalCase> {
  return withRequestConcurrency({ ifMatch, idempotencyKey: createIdempotencyKey() }, () =>
    apiFetch<RenewalCase>(`/renewals/${renewalId}/decision`, {
      method: "POST",
      body: JSON.stringify({
        decision: payload.decision,
        reason: payload.reason.trim(),
        new_expiry_date: payload.new_expiry_date || undefined,
        new_notice_period_days: payload.new_notice_period_days,
      }),
    }),
  );
}

export function recordRenewalNotice(
  renewalId: string,
  payload: { sent_at: string; method: NoticeMethod; reference: string },
  ifMatch: number,
): Promise<RenewalCase> {
  return withRequestConcurrency({ ifMatch, idempotencyKey: createIdempotencyKey() }, () =>
    apiFetch<RenewalCase>(`/renewals/${renewalId}/notice`, {
      method: "POST",
      body: JSON.stringify({
        sent_at: payload.sent_at,
        method: payload.method,
        reference: payload.reference.trim(),
      }),
    }),
  );
}

export function fetchDueRenewals(days = 90): Promise<DueRenewalItem[]> {
  return apiFetch<DueRenewalItem[]>(`/renewals/due?days=${days}`);
}

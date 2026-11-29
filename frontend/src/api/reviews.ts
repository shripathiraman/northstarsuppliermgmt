import type { UserSummary } from "./auth";
import { apiFetch } from "./client";
import type { ApproverRole, ContractCategory, ContractStatus } from "./contracts";

export type ReviewCyclePurpose = "INITIAL_APPROVAL" | "AMENDMENT" | "RENEWAL";
export type ReviewCycleStatus =
  | "OPEN"
  | "IN_REVIEW"
  | "APPROVED"
  | "RETURNED"
  | "REJECTED";
export type ReviewStepStatus =
  | "PENDING"
  | "IN_REVIEW"
  | "APPROVED"
  | "RETURNED"
  | "REJECTED"
  | "SKIPPED";
export type ReviewStepDecision = "APPROVE" | "RETURN" | "REJECT";
export type ReviewDecisionCategory =
  | "PRICING"
  | "LEGAL_TERMS"
  | "SECURITY_COMPLIANCE"
  | "MISSING_INFORMATION"
  | "OTHER";
export type RenewalDecision = "RENEW" | "RENEGOTIATE" | "TERMINATE";
export type NoticeMethod = "EMAIL" | "REGISTERED_LETTER" | "PORTAL" | "OTHER";

export interface ReviewStep {
  id: string;
  cycle_id: string;
  reviewer_user_id: string;
  role: ApproverRole;
  sequence: number;
  status: ReviewStepStatus;
  due_date: string | null;
  checklist: Record<string, boolean> | null;
  decision: ReviewStepDecision | null;
  decision_category: ReviewDecisionCategory | null;
  decision_reason: string | null;
  owner_response: string | null;
  responded_at: string | null;
  decided_at: string | null;
  delegated_from_user_id: string | null;
  delegated_at: string | null;
  is_overdue: boolean;
  reviewer: UserSummary;
  delegated_from: UserSummary | null;
}

export interface ReviewRoundEvent {
  id: string;
  cycle_id: string;
  round_no: number;
  event_type: string;
  actor_user_id: string | null;
  actor: UserSummary | null;
  step_id: string | null;
  role: ApproverRole | null;
  decision: string | null;
  decision_category: string | null;
  reason: string | null;
  owner_response: string | null;
  version_no: number | null;
  payload: Record<string, unknown> | null;
  created_at: string;
}

export interface ReviewCycle {
  id: string;
  contract_id: string;
  round_no: number;
  current_round: number;
  purpose: ReviewCyclePurpose;
  status: ReviewCycleStatus;
  contract_version_id: string | null;
  baseline_version_id: string | null;
  created_by: string;
  submitted_by: string | null;
  submitted_at: string | null;
  closed_at: string | null;
  proposed_value: number | null;
  proposed_currency: string | null;
  proposed_start_date: string | null;
  proposed_expiry_date: string | null;
  proposed_notice_period_days: number | null;
  proposed_uplift: string | null;
  proposed_auto_renewal: boolean | null;
  change_summary: string | null;
  renewal_decision: RenewalDecision | null;
  renewal_decision_reason: string | null;
  renewal_decided_by: string | null;
  renewal_decided_at: string | null;
  new_expiry_date: string | null;
  new_notice_period_days: number | null;
  notice_sent_at: string | null;
  notice_method: NoticeMethod | null;
  notice_reference: string | null;
  notice_on_time: boolean | null;
  version: number;
  created_at: string;
  updated_at: string;
  steps: ReviewStep[];
  round_events: ReviewRoundEvent[];
}

export interface ReadinessResponse {
  can_submit: boolean;
  blocking_reasons: string[];
  required_roles: ApproverRole[];
  suggested_due_date: string;
  cycle: ReviewCycle | null;
  history: ReviewCycle[];
}

export interface DiffLine {
  field: string;
  label: string;
  previous: string | null;
  current: string | null;
}

export interface KeyTermsCard {
  value: number | null;
  currency: string | null;
  uplift: string | null;
  start_date: string;
  expiry_date: string;
  notice_period_days: number;
  notice_deadline: string;
  auto_renewal: boolean;
}

export interface ChecklistItem {
  key: string;
  label: string;
  checked: boolean;
}

export interface ReviewView {
  cycle_id: string;
  contract_id: string;
  contract_ref: string;
  contract_title: string;
  category: ContractCategory | null;
  purpose: ReviewCyclePurpose;
  status: ReviewCycleStatus;
  current_round: number;
  document_version_id: string | null;
  document_version_no: number | null;
  document_file_name: string | null;
  document_mime_type: string | null;
  document_note: string | null;
  baseline_version_no: number | null;
  new_document_uploaded: boolean;
  what_changed: DiffLine[];
  key_terms: KeyTermsCard;
  active_step: ReviewStep | null;
  my_step: ReviewStep | null;
  checklist: ChecklistItem[];
  recorded_decision_current_round: ReviewStepDecision | null;
  recorded_at_current_round: string | null;
  recorded_reason_current_round: string | null;
  round_events: ReviewRoundEvent[];
}

export interface ReviewCycleCreateRequest {
  contract_id: string;
  purpose: ReviewCyclePurpose;
  contract_version_id?: string | null;
  proposed_value?: number | null;
  proposed_currency?: string | null;
  proposed_start_date?: string | null;
  proposed_expiry_date?: string | null;
  proposed_notice_period_days?: number | null;
  proposed_uplift?: string | null;
  proposed_auto_renewal?: boolean | null;
  change_summary?: string | null;
}

export interface ReviewStepInput {
  reviewer_user_id: string;
  role: ApproverRole;
  sequence?: number;
  due_date?: string | null;
}

export interface ReviewStepDecisionPayload {
  decision: ReviewStepDecision;
  decision_category?: ReviewDecisionCategory;
  decision_reason?: string;
  checklist?: Record<string, boolean>;
  expected_version_id?: string | null;
}

export interface ReviewStepDelegatePayload {
  delegatee_user_id: string;
  reason: string;
}

export interface StepOwnerResponseInput {
  step_id: string;
  owner_response: string;
}

export interface ReviewCycleResubmitPayload {
  contract_version_id?: string | null;
  step_responses?: StepOwnerResponseInput[];
  proposed_value?: number | null;
  proposed_currency?: string | null;
  proposed_start_date?: string | null;
  proposed_expiry_date?: string | null;
  proposed_notice_period_days?: number | null;
  proposed_uplift?: string | null;
  proposed_auto_renewal?: boolean | null;
  change_summary?: string | null;
}

export interface RenewalOutcomePayload {
  decision: RenewalDecision;
  reason: string;
  new_expiry_date?: string | null;
  new_notice_period_days?: number | null;
}

export interface ReviewNoticePayload {
  sent_at: string;
  method: NoticeMethod;
  reference: string;
}

export interface DueReviewItem {
  contract_id: string;
  contract_ref: string;
  title: string;
  supplier_name: string;
  status: ContractStatus;
  expiry_date: string;
  notice_deadline: string;
  days_to_notice: number;
  cycle_id: string | null;
  cycle_purpose: ReviewCyclePurpose | null;
  cycle_status: ReviewCycleStatus | null;
  renewal_decision: RenewalDecision | null;
  active_step_role: ApproverRole | null;
  active_step_due_date: string | null;
}

export function fetchContractReviewReadiness(contractId: string): Promise<ReadinessResponse> {
  return apiFetch<ReadinessResponse>(`/contracts/${contractId}/review-cycles/current`);
}

export function fetchDueReviews(days = 90): Promise<DueReviewItem[]> {
  return apiFetch<DueReviewItem[]>(`/review-cycles/due?days=${days}`);
}

export function fetchReviewCycle(cycleId: string): Promise<ReviewCycle> {
  return apiFetch<ReviewCycle>(`/review-cycles/${cycleId}`);
}

export function fetchReviewView(cycleId: string): Promise<ReviewView> {
  return apiFetch<ReviewView>(`/review-cycles/${cycleId}/review-view`);
}

export function createReviewCycle(payload: ReviewCycleCreateRequest): Promise<ReviewCycle> {
  return apiFetch<ReviewCycle>("/review-cycles", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function assignReviewSteps(
  cycleId: string,
  steps: ReviewStepInput[],
  ifMatch?: number | string | null,
): Promise<ReviewCycle> {
  return apiFetch<ReviewCycle>(`/review-cycles/${cycleId}/steps`, {
    method: "PUT",
    ifMatch,
    body: JSON.stringify({ steps }),
  });
}

export function submitReviewCycle(
  cycleId: string,
  ifMatch?: number | string | null,
): Promise<ReviewCycle> {
  return apiFetch<ReviewCycle>(`/review-cycles/${cycleId}/submit`, {
    method: "POST",
    ifMatch,
  });
}

export function recordReviewStepDecision(
  cycleId: string,
  stepId: string,
  payload: ReviewStepDecisionPayload,
  ifMatch?: number | string | null,
): Promise<ReviewCycle> {
  return apiFetch<ReviewCycle>(`/review-cycles/${cycleId}/steps/${stepId}/decision`, {
    method: "POST",
    ifMatch,
    body: JSON.stringify(payload),
  });
}

export function delegateReviewStep(
  cycleId: string,
  stepId: string,
  payload: ReviewStepDelegatePayload,
  ifMatch?: number | string | null,
): Promise<ReviewCycle> {
  return apiFetch<ReviewCycle>(`/review-cycles/${cycleId}/steps/${stepId}/delegate`, {
    method: "POST",
    ifMatch,
    body: JSON.stringify(payload),
  });
}

export function resubmitReviewCycle(
  cycleId: string,
  payload: ReviewCycleResubmitPayload,
  ifMatch?: number | string | null,
): Promise<ReviewCycle> {
  return apiFetch<ReviewCycle>(`/review-cycles/${cycleId}/resubmit`, {
    method: "POST",
    ifMatch,
    body: JSON.stringify(payload),
  });
}

export function recordRenewalOutcome(
  cycleId: string,
  payload: RenewalOutcomePayload,
  ifMatch?: number | string | null,
): Promise<ReviewCycle> {
  return apiFetch<ReviewCycle>(`/review-cycles/${cycleId}/renewal-decision`, {
    method: "POST",
    ifMatch,
    body: JSON.stringify(payload),
  });
}

export function recordReviewNotice(
  cycleId: string,
  payload: ReviewNoticePayload,
  ifMatch?: number | string | null,
): Promise<ReviewCycle> {
  return apiFetch<ReviewCycle>(`/review-cycles/${cycleId}/notice`, {
    method: "POST",
    ifMatch,
    body: JSON.stringify(payload),
  });
}

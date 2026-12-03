import {
  AlertCircle,
  CalendarClock,
  CheckCircle2,
  Clock,
  Eye,
  FileCheck2,
  History,
  MailCheck,
  Plus,
  RotateCcw,
  Send,
  ShieldAlert,
  UserCheck,
  Users,
  XCircle,
} from "lucide-react";
import { useState } from "react";
import type {
  ContractDetail,
  ReadinessResponse,
  ReviewCycle,
  ReviewCyclePurpose,
  ReviewStep,
  UserSummary,
} from "../../api";
import {
  formatCyclePurpose,
  formatCycleStatus,
  formatDate,
  formatDateTime,
  formatDecisionCategory,
  formatNoticeMethod,
  formatRenewalDecision,
  formatStepStatus,
  formatUserRole,
} from "../../utils/format";

interface ReviewCyclePanelProps {
  contract: ContractDetail;
  currentUser: UserSummary;
  readiness?: ReadinessResponse;
  submittingCycle: boolean;
  onOpenCycle: (defaultPurpose: ReviewCyclePurpose) => void;
  onManageSteps: (cycle: ReviewCycle) => void;
  onSubmitCycle: (cycle: ReviewCycle) => void;
  onResubmitCycle: (cycle: ReviewCycle) => void;
  onOpenReviewScreen: (cycle: ReviewCycle) => void;
  onDelegateStep: (cycle: ReviewCycle, step: ReviewStep) => void;
  onRecordRenewalOutcome: (cycle: ReviewCycle) => void;
  onRecordNoticeProof: (cycle: ReviewCycle) => void;
  layout?: "compact" | "wide";
}

const STEP_BADGE_MAP: Record<string, string> = {
  APPROVED: "border-(--color-success-border) bg-(--color-success-bg) text-(--color-success-fg)",
  IN_REVIEW: "border-(--color-info-border) bg-(--color-info-bg) text-(--color-info-fg)",
  RETURNED: "border-(--color-warning-border) bg-(--color-warning-bg) text-(--color-warning-fg)",
  REJECTED: "border-(--color-danger-border) bg-(--color-danger-bg) text-(--color-danger-fg)",
  PENDING: "border-(--color-border) bg-(--color-card) text-(--color-muted-foreground)",
  SKIPPED: "border-(--color-border) bg-(--color-muted) text-(--color-muted-foreground)",
};

export function ReviewCyclePanel({
  contract,
  currentUser,
  readiness,
  submittingCycle,
  onOpenCycle,
  onManageSteps,
  onSubmitCycle,
  onResubmitCycle,
  onOpenReviewScreen,
  onDelegateStep,
  onRecordRenewalOutcome,
  onRecordNoticeProof,
  layout = "compact",
}: ReviewCyclePanelProps) {
  const [showHistory, setShowHistory] = useState(false);

  const cycle = readiness?.cycle ?? contract.current_cycle ?? null;
  const historyCycles = readiness?.history ?? contract.review_cycles ?? [];

  const isOwner = contract.owner.id === currentUser.id;
  const isProcurement = currentUser.role === "PROCUREMENT";
  const isAdmin = currentUser.role === "ADMIN";
  const canManageCycle = isOwner || isProcurement || isAdmin;

  const canOpenInitial =
    canManageCycle && contract.status === "DRAFT" && (!cycle || cycle.status === "REJECTED");
  const canOpenAmendmentOrRenewal =
    canManageCycle &&
    (contract.status === "APPROVED" || contract.status === "SIGNED" || contract.status === "ACTIVE") &&
    (!cycle ||
      cycle.status === "APPROVED" ||
      cycle.status === "REJECTED");

  const defaultNewPurpose: ReviewCyclePurpose =
    contract.status === "DRAFT"
      ? "INITIAL_APPROVAL"
      : !contract.is_expired && contract.days_to_notice <= 120
        ? "RENEWAL"
        : "AMENDMENT";

  const activeStep =
    cycle?.steps.find((s) => s.status === "IN_REVIEW") ?? null;
  const isAssignedToActiveStep = Boolean(activeStep && activeStep.reviewer_user_id === currentUser.id);
  const canSubmit = Boolean(readiness?.can_submit);
  const blockingReasons = readiness?.blocking_reasons ?? [];

  const isCycleReviewer = Boolean(
    cycle?.steps.some((s) => s.reviewer_user_id === currentUser.id),
  );
  const canRecordOutcome =
    Boolean(cycle) &&
    cycle?.purpose === "RENEWAL" &&
    cycle.status === "APPROVED" &&
    !cycle.renewal_decision &&
    (isOwner || isProcurement) &&
    !isAdmin &&
    !isCycleReviewer;

  const canRecordNotice =
    Boolean(cycle) &&
    cycle?.purpose === "RENEWAL" &&
    Boolean(cycle?.renewal_decision) &&
    !cycle?.notice_sent_at &&
    (isOwner || isProcurement) &&
    !isAdmin;

  const pastRoundsAndCyclesCount =
    (cycle?.round_events.length ?? 0) +
    historyCycles.filter((h) => h.id !== cycle?.id).length;

  return (
    <section
      aria-label="Review cycle"
      className={`rounded-md border border-(--color-border) bg-(--color-card) shadow-xs ${
        layout === "wide" ? "p-6" : "p-4"
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-(--color-border) pb-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-bold text-(--color-foreground)">Review cycle</h3>
            {cycle && (
              <>
                <span className="rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-2 py-0.5 text-[11px] font-semibold text-(--color-foreground)">
                  {formatCyclePurpose(cycle.purpose)}
                </span>
                <span
                  className={`rounded-sm border px-2 py-0.5 text-[11px] font-semibold ${
                    cycle.status === "APPROVED"
                      ? "border-(--color-success-border) bg-(--color-success-bg) text-(--color-success-fg)"
                      : cycle.status === "RETURNED"
                        ? "border-(--color-warning-border) bg-(--color-warning-bg) text-(--color-warning-fg)"
                        : cycle.status === "REJECTED"
                          ? "border-(--color-danger-border) bg-(--color-danger-bg) text-(--color-danger-fg)"
                          : "border-(--color-info-border) bg-(--color-info-bg) text-(--color-info-fg)"
                  }`}
                >
                  {formatCycleStatus(cycle.status)} · Round {cycle.current_round}
                </span>
              </>
            )}
          </div>
          {readiness && (
            <p className="mt-1 text-[11px] text-(--color-muted-foreground)">
              Required roles: {readiness.required_roles.map(formatUserRole).join(", ")}
            </p>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {canOpenInitial && (
            <button
              type="button"
              onClick={() => onOpenCycle("INITIAL_APPROVAL")}
              className="inline-flex h-8 cursor-pointer items-center gap-1 rounded-sm bg-(--color-primary) px-3 text-xs font-semibold text-(--color-on-primary) hover:opacity-90"
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              Open review cycle
            </button>
          )}
          {canOpenAmendmentOrRenewal && (
            <button
              type="button"
              onClick={() => onOpenCycle(defaultNewPurpose)}
              className="inline-flex h-8 cursor-pointer items-center gap-1 rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 text-xs font-semibold text-(--color-foreground) hover:bg-(--color-surface-subtle)"
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              Start renewal / amendment
            </button>
          )}
          {pastRoundsAndCyclesCount > 0 && (
            <button
              type="button"
              onClick={() => setShowHistory((v) => !v)}
              aria-expanded={showHistory}
              className="inline-flex h-8 cursor-pointer items-center gap-1 rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 text-xs font-semibold text-(--color-muted-foreground) hover:bg-(--color-surface-subtle) hover:text-(--color-foreground)"
            >
              <History className="h-3.5 w-3.5" aria-hidden="true" />
              History
            </button>
          )}
        </div>
      </div>

      {!cycle ? (
        <div className="mt-3 rounded-sm border border-dashed border-(--color-border) bg-(--color-surface-subtle) px-4 py-4 text-center text-xs text-(--color-muted-foreground)">
          No review cycle opened yet. Open a cycle to assign required reviewers and submit for review.
        </div>
      ) : (
        <div className="mt-3 space-y-3">
          {/* Action bar for OPEN / IN_REVIEW / RETURNED */}
          <div className="flex flex-wrap items-center gap-2">
            {canManageCycle && cycle.status === "OPEN" && (
              <>
                <button
                  type="button"
                  onClick={() => onManageSteps(cycle)}
                  className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-sm border border-(--color-border) bg-(--color-card) px-3 text-xs font-semibold text-(--color-foreground) hover:bg-(--color-surface-subtle)"
                >
                  <Users className="h-3.5 w-3.5" aria-hidden="true" />
                  {cycle.steps.length === 0 ? "Assign reviewers" : "Manage reviewers"}
                </button>
                <button
                  type="button"
                  disabled={!canSubmit || submittingCycle}
                  onClick={() => onSubmitCycle(cycle)}
                  className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-sm bg-(--color-primary) px-3 text-xs font-semibold text-(--color-on-primary) hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <Send className="h-3.5 w-3.5" aria-hidden="true" />
                  {submittingCycle ? "Submitting..." : "Submit for review"}
                </button>
              </>
            )}

            {canManageCycle && cycle.status === "RETURNED" && (
              <button
                type="button"
                onClick={() => onResubmitCycle(cycle)}
                className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-sm bg-(--color-primary) px-3 text-xs font-semibold text-(--color-on-primary) hover:opacity-90"
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                Resubmit for review
              </button>
            )}

            <button
              type="button"
              onClick={() => onOpenReviewScreen(cycle)}
              className={`inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-sm px-3 text-xs font-semibold ${
                isAssignedToActiveStep
                  ? "bg-(--color-accent) text-(--color-on-primary) hover:opacity-90"
                  : "border border-(--color-border) bg-(--color-card) text-(--color-foreground) hover:bg-(--color-surface-subtle)"
              }`}
            >
              <Eye className="h-3.5 w-3.5" aria-hidden="true" />
              {isAssignedToActiveStep ? "Review & decide" : "Open review screen"}
            </button>
          </div>

          {/* Explicit blocking reasons when Submit is disabled in OPEN */}
          {cycle.status === "OPEN" && !canSubmit && blockingReasons.length > 0 && (
            <div
              role="status"
              aria-label="Submit readiness blockers"
              className="rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) p-3 text-xs text-(--color-warning-fg)"
            >
              <div className="flex items-center gap-1.5 font-semibold">
                <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                Submit for review is disabled until these requirements are met:
              </div>
              <ul className="mt-1.5 list-disc space-y-0.5 pl-5 text-(--color-foreground)">
                {blockingReasons.map((reason) => (
                  <li key={reason}>{reason}</li>
                ))}
              </ul>
            </div>
          )}

          {/* Signed copy prompt after INITIAL_APPROVAL is APPROVED (O3) */}
          {cycle.purpose === "INITIAL_APPROVAL" &&
            cycle.status === "APPROVED" &&
            !contract.has_signed_copy &&
            contract.status === "APPROVED" && (
              <div className="flex items-start gap-2 rounded-sm border border-(--color-info-border) bg-(--color-info-bg) px-3 py-2.5 text-xs text-(--color-foreground)">
                <FileCheck2 className="mt-0.5 h-4 w-4 shrink-0 text-(--color-accent)" aria-hidden="true" />
                <span>
                  Version approved. Upload a <strong>signed copy</strong> in Documents to activate this contract automatically.
                </span>
              </div>
            )}

          {/* Renewal outcome & Notice proof */}
          {cycle.purpose === "RENEWAL" && cycle.status === "APPROVED" && (
            <div className="space-y-2 rounded-sm border border-(--color-border) bg-(--color-surface-subtle) p-3 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-(--color-foreground)">
                  Renewal outcome
                </span>
                <div className="flex items-center gap-2">
                  {canRecordOutcome && (
                    <button
                      type="button"
                      onClick={() => onRecordRenewalOutcome(cycle)}
                      className="inline-flex h-7.5 cursor-pointer items-center gap-1 rounded-sm bg-(--color-primary) px-2.5 text-xs font-semibold text-(--color-on-primary) hover:opacity-90"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                      Record outcome
                    </button>
                  )}
                  {canRecordNotice && (
                    <button
                      type="button"
                      onClick={() => onRecordNoticeProof(cycle)}
                      className="inline-flex h-7.5 cursor-pointer items-center gap-1 rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 text-xs font-semibold text-(--color-foreground) hover:bg-(--color-surface-subtle)"
                    >
                      <MailCheck className="h-3.5 w-3.5" aria-hidden="true" />
                      Record notice proof
                    </button>
                  )}
                </div>
              </div>
              {cycle.renewal_decision ? (
                <div className="space-y-1 text-(--color-foreground)">
                  <div>
                    Decision:{" "}
                    <strong>{formatRenewalDecision(cycle.renewal_decision)}</strong> —{" "}
                    {cycle.renewal_decision_reason}
                  </div>
                  {cycle.notice_sent_at && cycle.notice_method && (
                    <div className="flex flex-wrap items-center gap-2 text-(--color-muted-foreground)">
                      <span>
                        Notice sent {formatDateTime(cycle.notice_sent_at)} via{" "}
                        {formatNoticeMethod(cycle.notice_method)} ({cycle.notice_reference})
                      </span>
                      <span
                        className={`rounded-sm border px-1.5 py-0.5 text-[10px] font-semibold ${
                          cycle.notice_on_time
                            ? "border-(--color-success-border) bg-(--color-success-bg) text-(--color-success-fg)"
                            : "border-(--color-danger-border) bg-(--color-danger-bg) text-(--color-danger-fg)"
                        }`}
                      >
                        {cycle.notice_on_time ? "On time" : "Late notice"}
                      </span>
                    </div>
                  )}
                </div>
              ) : (
                <p className="text-(--color-muted-foreground)">
                  All reviewers approved. Waiting for Owner or Procurement to record the renewal decision.
                </p>
              )}
            </div>
          )}

          {/* Rejected banner */}
          {cycle.status === "REJECTED" && (
            <div className="flex items-start gap-2 rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-3 py-2.5 text-xs text-(--color-danger-fg)">
              <XCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>
                This review cycle was rejected and closed. Open a new review cycle when ready to restart.
              </span>
            </div>
          )}

          {/* Sequential step list */}
          {cycle.steps.length === 0 ? (
            <p className="text-xs text-(--color-muted-foreground)">
              No reviewer steps assigned yet.
            </p>
          ) : (
            <ol
              className={
                layout === "wide"
                  ? "grid grid-cols-1 gap-2.5 md:grid-cols-2 xl:grid-cols-3"
                  : "space-y-2"
              }
              aria-label="Sequential review steps"
            >
              {[...cycle.steps]
                .sort((a, b) => a.sequence - b.sequence)
                .map((step) => {
                  const canDelegate =
                    (cycle.status === "IN_REVIEW" || cycle.status === "RETURNED") &&
                    (step.status === "PENDING" || step.status === "IN_REVIEW") &&
                    (step.reviewer_user_id === currentUser.id || isProcurement || isAdmin);
                  return (
                    <li
                      key={step.id}
                      className="rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-3 py-2.5 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-mono text-[11px] font-semibold text-(--color-muted-foreground)">
                            #{step.sequence}
                          </span>
                          <span className="font-semibold text-(--color-foreground)">
                            {step.reviewer.full_name}
                          </span>
                          <span className="rounded-sm border border-(--color-border) bg-(--color-card) px-1.5 py-0.5 text-[10px] font-semibold text-(--color-muted-foreground)">
                            {formatUserRole(step.role)}
                          </span>
                          {step.delegated_from && (
                            <span
                              className="inline-flex items-center gap-1 rounded-sm border border-(--color-info-border) bg-(--color-info-bg) px-1.5 py-0.5 text-[10px] font-medium text-(--color-info-fg)"
                              title={`Delegated from ${step.delegated_from.full_name}`}
                            >
                              <UserCheck className="h-3 w-3" aria-hidden="true" />
                              Delegated from {step.delegated_from.full_name}
                            </span>
                          )}
                        </div>

                        <div className="flex flex-wrap items-center gap-1.5">
                          {step.is_overdue && (
                            <span className="inline-flex items-center gap-1 rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-1.5 py-0.5 text-[10px] font-semibold text-(--color-danger-fg)">
                              <Clock className="h-3 w-3" aria-hidden="true" />
                              Overdue
                            </span>
                          )}
                          <span
                            className={`rounded-sm border px-2 py-0.5 text-[10px] font-semibold ${STEP_BADGE_MAP[step.status] ?? STEP_BADGE_MAP.PENDING}`}
                          >
                            {formatStepStatus(step.status)}
                          </span>
                          {canDelegate && (
                            <button
                              type="button"
                              onClick={() => onDelegateStep(cycle, step)}
                              className="cursor-pointer rounded-sm border border-(--color-border) bg-(--color-card) px-2 py-0.5 text-[10px] font-semibold text-(--color-foreground) hover:bg-(--color-muted)"
                            >
                              Delegate
                            </button>
                          )}
                        </div>
                      </div>

                      {step.due_date && (
                        <div className="mt-1 flex items-center gap-1 text-[11px] text-(--color-muted-foreground)">
                          <CalendarClock className="h-3 w-3" aria-hidden="true" />
                          Due {formatDate(step.due_date)}
                        </div>
                      )}

                      {step.decision_reason && (
                        <div className="mt-1.5 rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 py-1.5 text-[11px] text-(--color-foreground)">
                          <span className="font-semibold">
                            {step.decision_category
                              ? `${formatDecisionCategory(step.decision_category)}: `
                              : ""}
                          </span>
                          {step.decision_reason}
                        </div>
                      )}

                      {step.owner_response && (
                        <div className="mt-1 rounded-sm border border-(--color-info-border) bg-(--color-info-bg) px-2.5 py-1.5 text-[11px] text-(--color-foreground)">
                          <span className="font-semibold">Owner response: </span>
                          {step.owner_response}
                        </div>
                      )}
                    </li>
                  );
                })}
            </ol>
          )}

          {isAdmin && activeStep && (
            <div className="flex items-center gap-1.5 text-[11px] text-(--color-muted-foreground)">
              <ShieldAlert className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              Admin cannot approve or decide steps on a reviewer’s behalf; use Delegate if reassignment is needed.
            </div>
          )}

          {/* Round history */}
          {showHistory && (
            <div className="space-y-2 border-t border-(--color-border) pt-3">
              <h4 className="text-xs font-bold text-(--color-foreground)">
                Round & cycle history
              </h4>
              {cycle.round_events.length > 0 ? (
                <ul className="space-y-1.5 text-[11px]">
                  {cycle.round_events.map((ev) => (
                    <li
                      key={ev.id}
                      className="rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-2.5 py-1.5"
                    >
                      <div className="flex items-center justify-between gap-2 font-semibold text-(--color-foreground)">
                        <span>
                          Round {ev.round_no} · {ev.event_type.replace(/_/g, " ")}
                          {ev.role ? ` (${formatUserRole(ev.role)})` : ""}
                        </span>
                        <span className="font-normal text-(--color-muted-foreground)">
                          {formatDateTime(ev.created_at)}
                        </span>
                      </div>
                      {ev.reason && <p className="mt-0.5 text-(--color-foreground)">{ev.reason}</p>}
                      {ev.owner_response && (
                        <p className="mt-0.5 text-(--color-info-fg)">
                          Owner response: {ev.owner_response}
                        </p>
                      )}
                    </li>
                  ))}
                </ul>
              ) : null}

              {historyCycles
                .filter((h) => h.id !== cycle.id)
                .map((h) => (
                  <div
                    key={h.id}
                    className="flex items-center justify-between rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-2.5 py-1.5 text-[11px]"
                  >
                    <span className="font-semibold text-(--color-foreground)">
                      {formatCyclePurpose(h.purpose)} · {formatCycleStatus(h.status)} (Round {h.current_round})
                    </span>
                    <span className="text-(--color-muted-foreground)">
                      {formatDateTime(h.created_at)}
                    </span>
                  </div>
                ))}
            </div>
          )}
        </div>
      )}
    </section>
  );
}

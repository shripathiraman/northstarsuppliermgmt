import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardCheck,
  ExternalLink,
  FileText,
  GitCompareArrows,
  History,
  RotateCcw,
  ShieldAlert,
  XCircle,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import {
  fetchReviewView,
  recordReviewStepDecision,
  withRequestConcurrency,
  type ContractDetail,
  type ReviewCycle,
  type ReviewDecisionCategory,
  type ReviewStepDecision,
  type ReviewView,
  type UserSummary,
} from "../../api";
import { isStaleVersionError, useStableIdempotencyKey } from "../../utils/concurrency";
import {
  formatApiError,
  formatCurrency,
  formatCyclePurpose,
  formatCycleStatus,
  formatDate,
  formatDateTime,
  formatDecisionCategory,
  formatStepDecision,
  formatUserRole,
} from "../../utils/format";
import { ModalShell } from "../common/ModalShell";

interface ReviewPanelModalProps {
  contract: ContractDetail;
  cycle: ReviewCycle;
  currentUser: UserSummary;
  initialView?: ReviewView;
  onViewSource: (versionId: string) => void;
  onClose: () => void;
  onSubmitted: () => void;
}

const CATEGORIES: ReviewDecisionCategory[] = [
  "LEGAL_TERMS",
  "PRICING",
  "SECURITY_COMPLIANCE",
  "MISSING_INFORMATION",
  "OTHER",
];

export function ReviewPanelModal({
  contract,
  cycle,
  currentUser,
  initialView,
  onViewSource,
  onClose,
  onSubmitted,
}: ReviewPanelModalProps) {
  const viewQuery = useQuery({
    queryKey: ["review-view", cycle.id],
    queryFn: () => fetchReviewView(cycle.id),
    enabled: !initialView,
    initialData: initialView,
  });

  const view = viewQuery.data;
  const [checklistState, setChecklistState] = useState<Record<string, boolean>>({});
  const [decisionCategory, setDecisionCategory] = useState<ReviewDecisionCategory>("LEGAL_TERMS");
  const [decisionReason, setDecisionReason] = useState("");
  const [confirmReject, setConfirmReject] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isStale, setIsStale] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const submittingRef = useRef(false);
  const idempotency = useStableIdempotencyKey();

  useEffect(() => {
    if (!view?.checklist) return;
    const next: Record<string, boolean> = {};
    for (const item of view.checklist) {
      next[item.key] = item.checked;
    }
    setChecklistState(next);
  }, [view]);

  const isAdmin = currentUser.role === "ADMIN";
  const canDecide =
    !isAdmin &&
    view?.status === "IN_REVIEW" &&
    view.my_step !== null &&
    view.active_step !== null &&
    view.my_step.id === view.active_step.id &&
    view.my_step.status === "IN_REVIEW";

  async function submitDecision(decision: ReviewStepDecision) {
    const myStep = view?.my_step;
    if (submittingRef.current || !view || !myStep) return;
    if (decision !== "APPROVE") {
      if (!decisionReason.trim()) {
        setError(
          `Provide a reason before choosing ${decision === "RETURN" ? "Return" : "Reject"}.`,
        );
        return;
      }
      if (decision === "REJECT" && !confirmReject) {
        setConfirmReject(true);
        return;
      }
    }

    submittingRef.current = true;
    setSubmitting(true);
    setError(null);
    setIsStale(false);
    try {
      const payload = {
        decision,
        ...(decision !== "APPROVE"
          ? { decision_category: decisionCategory, decision_reason: decisionReason.trim() }
          : decisionReason.trim()
            ? { decision_reason: decisionReason.trim() }
            : {}),
        checklist: checklistState,
        expected_version_id: view.document_version_id,
      };
      const key = idempotency.getKeyFor({
        cycleId: cycle.id,
        stepId: myStep.id,
        version: cycle.version,
        payload,
      });
      await withRequestConcurrency(
        { idempotencyKey: key, ifMatch: cycle.version },
        () => recordReviewStepDecision(cycle.id, myStep.id, payload, cycle.version),
      );
      idempotency.clearKey();
      onSubmitted();
      onClose();
    } catch (err: unknown) {
      if (isStaleVersionError(err)) {
        setIsStale(true);
        setError("This review cycle changed while you had it open. Refresh and review the latest state.");
      } else {
        setError(formatApiError(err, "Failed to record decision."));
      }
      setConfirmReject(false);
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  }

  return (
    <ModalShell
      title={`Review · ${contract.contract_ref} · ${formatCyclePurpose(cycle.purpose)}`}
      onClose={onClose}
      widthClass="max-w-3xl"
    >
      <div className="space-y-4 p-5">
        {viewQuery.isLoading && !view && (
          <div className="space-y-3">
            <div className="h-16 animate-pulse rounded-sm bg-(--color-muted)" />
            <div className="h-28 animate-pulse rounded-sm bg-(--color-muted)" />
          </div>
        )}

        {viewQuery.isError && (
          <div
            role="alert"
            className="rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-3.5 py-2.5 text-xs text-(--color-danger-fg)"
          >
            Unable to load reviewer screen. Try closing and reopening.
          </div>
        )}

        {view && (
          <>
            {/* Status header */}
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-(--color-muted-foreground)">
              <span>
                Cycle status: <strong className="text-(--color-foreground)">{formatCycleStatus(view.status)}</strong> · Round{" "}
                <strong className="text-(--color-foreground)">{view.current_round}</strong>
              </span>
              {view.active_step && (
                <span>
                  Active step: <strong className="text-(--color-foreground)">#{view.active_step.sequence} {formatUserRole(view.active_step.role)}</strong> ({view.active_step.reviewer.full_name})
                </span>
              )}
            </div>

            {/* Recorded: ... ONLY for current round */}
            {view.recorded_decision_current_round && (
              <div
                role="status"
                className="flex items-start gap-2 rounded-sm border border-(--color-success-border) bg-(--color-success-bg) px-3.5 py-2.5 text-xs text-(--color-success-fg)"
              >
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <div>
                  <strong>
                    Recorded: {formatStepDecision(view.recorded_decision_current_round)}
                  </strong>
                  {view.recorded_at_current_round
                    ? ` (${formatDateTime(view.recorded_at_current_round)})`
                    : ""}
                  {view.recorded_reason_current_round && (
                    <span className="block text-(--color-foreground)">
                      “{view.recorded_reason_current_round}”
                    </span>
                  )}
                </div>
              </div>
            )}

            {/* Admin strictly blocked from deciding */}
            {isAdmin && (
              <div className="flex items-start gap-2 rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) px-3.5 py-2.5 text-xs text-(--color-warning-fg)">
                <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <span>
                  Admin has read-only oversight here and cannot approve, return, or reject on
                  another reviewer’s behalf. Use Delegate in the Review cycle panel if reassignment is needed.
                </span>
              </div>
            )}

            {/* Document card */}
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-4 py-3 text-xs">
              <div className="flex items-start gap-2.5">
                <FileText className="mt-0.5 h-4 w-4 shrink-0 text-(--color-accent)" aria-hidden="true" />
                <div>
                  <div className="flex flex-wrap items-center gap-2 font-semibold text-(--color-foreground)">
                    <span>
                      {view.document_version_no
                        ? `Document v${view.document_version_no}: ${view.document_file_name}`
                        : "No document attached"}
                    </span>
                    {view.new_document_uploaded && (
                      <span className="rounded-sm border border-(--color-info-border) bg-(--color-info-bg) px-1.5 py-0.5 text-[10px] font-semibold text-(--color-info-fg)">
                        Updated version
                      </span>
                    )}
                  </div>
                  {view.document_note && (
                    <p className="mt-0.5 text-(--color-muted-foreground)">{view.document_note}</p>
                  )}
                </div>
              </div>
              {view.document_version_id && (
                <button
                  type="button"
                  onClick={() => {
                    if (view.document_version_id) {
                      onViewSource(view.document_version_id);
                    }
                  }}
                  className="inline-flex h-8 cursor-pointer items-center gap-1 rounded-sm border border-(--color-border) bg-(--color-card) px-3 text-xs font-semibold text-(--color-foreground) hover:bg-(--color-muted)"
                >
                  <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                  View document
                </button>
              )}
            </div>

            {/* What changed + Key terms 2-column grid */}
            <div className="grid gap-4 md:grid-cols-2">
              <section
                aria-label="What changed"
                className="rounded-sm border border-(--color-border) bg-(--color-card) p-3.5"
              >
                <div className="flex items-center gap-1.5 text-xs font-bold text-(--color-foreground)">
                  <GitCompareArrows className="h-3.5 w-3.5 text-(--color-accent)" aria-hidden="true" />
                  What changed
                  {view.baseline_version_no && (
                    <span className="font-normal text-(--color-muted-foreground)">
                      (vs v{view.baseline_version_no})
                    </span>
                  )}
                </div>
                {view.what_changed.length === 0 ? (
                  <p className="mt-2 text-xs text-(--color-muted-foreground)">
                    {view.baseline_version_no
                      ? "No term differences from baseline version."
                      : "Initial review — no prior approved baseline version."}
                  </p>
                ) : (
                  <dl className="mt-2 space-y-1.5 text-xs">
                    {view.what_changed.map((diff) => (
                      <div
                        key={diff.field}
                        className="rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-2.5 py-1.5"
                      >
                        <dt className="font-semibold text-(--color-foreground)">{diff.label}</dt>
                        <dd className="mt-0.5 text-[11px] text-(--color-muted-foreground)">
                          <span className="line-through">{diff.previous ?? "—"}</span>
                          {" → "}
                          <strong className="text-(--color-foreground)">
                            {diff.current ?? "—"}
                          </strong>
                        </dd>
                      </div>
                    ))}
                  </dl>
                )}
              </section>

              <section
                aria-label="Key terms"
                className="rounded-sm border border-(--color-border) bg-(--color-card) p-3.5"
              >
                <div className="text-xs font-bold text-(--color-foreground)">Key terms</div>
                <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-2 text-xs">
                  <div>
                    <dt className="text-[11px] text-(--color-muted-foreground)">Value</dt>
                    <dd className="font-semibold text-(--color-foreground)">
                      {formatCurrency(view.key_terms.value, view.key_terms.currency)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[11px] text-(--color-muted-foreground)">Uplift</dt>
                    <dd className="font-semibold text-(--color-foreground)">
                      {view.key_terms.uplift ?? "None"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[11px] text-(--color-muted-foreground)">Term</dt>
                    <dd className="font-semibold text-(--color-foreground)">
                      {formatDate(view.key_terms.start_date)} – {formatDate(view.key_terms.expiry_date)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[11px] text-(--color-muted-foreground)">Notice</dt>
                    <dd className="font-semibold text-(--color-foreground)">
                      {view.key_terms.notice_period_days}d (by {formatDate(view.key_terms.notice_deadline)})
                    </dd>
                  </div>
                  <div className="col-span-2">
                    <dt className="text-[11px] text-(--color-muted-foreground)">Auto-renewal</dt>
                    <dd className="font-semibold text-(--color-foreground)">
                      {view.key_terms.auto_renewal ? "Yes (auto-renews unless notice sent)" : "No"}
                    </dd>
                  </div>
                </dl>
              </section>
            </div>

            {/* Role-specific checklist */}
            {view.checklist.length > 0 && (
              <section
                aria-label="Role review checklist"
                className="rounded-sm border border-(--color-border) bg-(--color-surface-subtle) p-3.5"
              >
                <div className="flex items-center gap-1.5 text-xs font-bold text-(--color-foreground)">
                  <ClipboardCheck className="h-3.5 w-3.5 text-(--color-accent)" aria-hidden="true" />
                  {view.my_step
                    ? `${formatUserRole(view.my_step.role)} checklist`
                    : view.active_step
                      ? `${formatUserRole(view.active_step.role)} checklist`
                      : "Checklist"}
                </div>
                <div className="mt-2 grid gap-2 sm:grid-cols-3">
                  {view.checklist.map((item) => (
                    <label
                      key={item.key}
                      className={`flex items-center gap-2 rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 py-2 text-xs ${
                        canDecide ? "cursor-pointer" : "opacity-80"
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={Boolean(checklistState[item.key])}
                        disabled={!canDecide}
                        onChange={(e) =>
                          setChecklistState((prev) => ({
                            ...prev,
                            [item.key]: e.target.checked,
                          }))
                        }
                        className="h-4 w-4 rounded-sm border-(--color-border)"
                      />
                      <span className="font-medium text-(--color-foreground)">{item.label}</span>
                    </label>
                  ))}
                </div>
              </section>
            )}

            {/* Decision form for active assigned reviewer */}
            {canDecide && (
              <div className="space-y-3 rounded-sm border border-(--color-border) bg-(--color-card) p-3.5">
                {error && (
                  <div
                    role="alert"
                    className="flex flex-wrap items-center justify-between gap-2 rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-3 py-2 text-xs text-(--color-danger-fg)"
                  >
                    <div className="flex items-center gap-1.5">
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      <span>{error}</span>
                    </div>
                    {isStale && (
                      <button
                        type="button"
                        onClick={() => void viewQuery.refetch()}
                        className="cursor-pointer rounded-sm border border-(--color-danger-border) bg-(--color-card) px-2 py-0.5 font-semibold"
                      >
                        Reload
                      </button>
                    )}
                  </div>
                )}

                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor="review-decision-category"
                      className="block text-[11px] font-semibold text-(--color-muted-foreground)"
                    >
                      Category (required for Return / Reject)
                    </label>
                    <select
                      id="review-decision-category"
                      value={decisionCategory}
                      onChange={(e) => setDecisionCategory(e.target.value as ReviewDecisionCategory)}
                      className="mt-1 h-9 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 text-xs text-(--color-foreground)"
                    >
                      {CATEGORIES.map((c) => (
                        <option key={c} value={c}>
                          {formatDecisionCategory(c)}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div>
                  <label
                    htmlFor="review-decision-reason"
                    className="block text-[11px] font-semibold text-(--color-muted-foreground)"
                  >
                    Review notes / reason (required for Return or Reject)
                  </label>
                  <textarea
                    id="review-decision-reason"
                    rows={3}
                    maxLength={2000}
                    value={decisionReason}
                    onChange={(e) => {
                      setDecisionReason(e.target.value);
                      if (error) setError(null);
                      setConfirmReject(false);
                    }}
                    placeholder="Capture decision rationale or requested changes..."
                    className="mt-1 w-full rounded-sm border border-(--color-border) bg-(--color-card) p-2.5 text-xs text-(--color-foreground)"
                  />
                </div>

                {confirmReject && (
                  <div
                    role="alert"
                    className="rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-3 py-2 text-xs text-(--color-danger-fg)"
                  >
                    Rejecting permanently closes this review cycle. Click <strong>Confirm reject</strong> below to proceed.
                  </div>
                )}

                <div className="flex flex-wrap items-center justify-end gap-2 border-t border-(--color-border) pt-3">
                  <button
                    type="button"
                    disabled={submitting}
                    onClick={() => void submitDecision("REJECT")}
                    className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-3.5 text-xs font-semibold text-(--color-danger-fg) hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                    {confirmReject ? "Confirm reject" : "Reject"}
                  </button>
                  <button
                    type="button"
                    disabled={submitting}
                    onClick={() => void submitDecision("RETURN")}
                    className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) px-3.5 text-xs font-semibold text-(--color-warning-fg) hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                    Return
                  </button>
                  <button
                    type="button"
                    disabled={submitting}
                    onClick={() => void submitDecision("APPROVE")}
                    className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-sm bg-(--color-primary) px-4 text-xs font-semibold text-(--color-on-primary) hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                    {submitting ? "Saving..." : "Approve"}
                  </button>
                </div>
              </div>
            )}

            {/* Visible return reasons / round events history */}
            {view.round_events.length > 0 && (
              <div className="space-y-1.5 border-t border-(--color-border) pt-3">
                <div className="flex items-center gap-1.5 text-xs font-bold text-(--color-foreground)">
                  <History className="h-3.5 w-3.5" aria-hidden="true" />
                  Cycle round log
                </div>
                <ul className="space-y-1 text-[11px]">
                  {view.round_events.map((ev) => (
                    <li
                      key={ev.id}
                      className="rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-2.5 py-1.5"
                    >
                      <span className="font-semibold text-(--color-foreground)">
                        Round {ev.round_no} · {ev.event_type.replace(/_/g, " ")}
                      </span>{" "}
                      <span className="text-(--color-muted-foreground)">
                        ({formatDateTime(ev.created_at)})
                      </span>
                      {ev.reason && <div className="mt-0.5 text-(--color-foreground)">{ev.reason}</div>}
                      {ev.owner_response && (
                        <div className="mt-0.5 text-(--color-info-fg)">
                          Owner response: {ev.owner_response}
                        </div>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </>
        )}
      </div>
    </ModalShell>
  );
}

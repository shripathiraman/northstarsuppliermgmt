import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  RefreshCw,
  RotateCcw,
  Send,
  Users,
} from "lucide-react";
import type { ContractDetail, RenewalCase, UserSummary } from "../../api";
import { formatCurrency, formatDate } from "../../utils/format";

interface RenewalSectionProps {
  contract: ContractDetail;
  currentUser: UserSummary;
  renewalCase?: RenewalCase;
  onStartRenewal: () => void;
  onAssignReviewers: () => void;
  onResubmit: () => void;
  onRecommend: () => void;
  onDecide: () => void;
  onRecordNotice: () => void;
  resubmitting?: boolean;
}

const ELIGIBLE_STATUSES = ["APPROVED", "SIGNED", "ACTIVE"];

export function RenewalSection({
  contract,
  currentUser,
  renewalCase,
  onStartRenewal,
  onAssignReviewers,
  onResubmit,
  onRecommend,
  onDecide,
  onRecordNotice,
  resubmitting = false,
}: RenewalSectionProps) {
  const isProcOrAdmin =
    currentUser.role === "PROCUREMENT" || currentUser.role === "ADMIN";
  const isOwner = contract.owner.id === currentUser.id;
  const canStartRole = isProcOrAdmin || isOwner;

  const hasOpenCase =
    renewalCase?.status === "OPEN" || renewalCase?.status === "IN_REVIEW";
  const canStartState =
    !hasOpenCase &&
    ELIGIBLE_STATUSES.includes(contract.status) &&
    !contract.is_expired &&
    contract.days_to_notice <= 120;

  if (!renewalCase && !canStartState) {
    return null;
  }

  const allReviewsDone = Boolean(
    renewalCase &&
      renewalCase.reviews.length > 0 &&
      renewalCase.reviews.every((r) => r.status === "DONE"),
  );
  const hasReturnedReview = Boolean(
    renewalCase?.reviews.some((r) => r.status === "RETURNED"),
  );
  const isReviewer = Boolean(
    renewalCase?.reviews.some((r) => r.reviewer_user_id === currentUser.id),
  );
  const isRecommender = renewalCase?.recommended_by === currentUser.id;
  const canDecideFinal =
    isProcOrAdmin &&
    renewalCase?.status === "IN_REVIEW" &&
    allReviewsDone &&
    !isReviewer &&
    !isRecommender;

  return (
    <section
      aria-label="Renewal workflow"
      className="mt-4 rounded-md border border-(--color-border) bg-(--color-surface-subtle) p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <RefreshCw className="h-4 w-4 text-(--color-accent)" aria-hidden="true" />
          <h3 className="text-sm font-bold text-(--color-foreground)">Renewal</h3>
          {renewalCase && (
            <span className="rounded-sm border border-(--color-border) bg-(--color-card) px-2 py-0.5 text-xs font-semibold text-(--color-foreground)">
              {renewalCase.status}
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {canStartRole && canStartState && (
            <button
              type="button"
              onClick={onStartRenewal}
              className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-sm bg-(--color-primary) px-3 text-xs font-semibold text-(--color-on-primary) hover:opacity-90 focus-visible:outline-2 focus-visible:outline-(--color-ring)"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              Start renewal
            </button>
          )}

          {isProcOrAdmin &&
            renewalCase &&
            (renewalCase.status === "OPEN" || renewalCase.status === "IN_REVIEW") && (
              <button
                type="button"
                onClick={onAssignReviewers}
                className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-sm border border-(--color-border) bg-(--color-card) px-3 text-xs font-semibold text-(--color-foreground) hover:bg-(--color-muted)"
              >
                <Users className="h-3.5 w-3.5" aria-hidden="true" />
                {renewalCase.reviews.length > 0 ? "Edit reviewers" : "Assign reviewers"}
              </button>
            )}

          {isProcOrAdmin &&
            renewalCase?.status === "OPEN" &&
            hasReturnedReview && (
              <button
                type="button"
                disabled={resubmitting}
                onClick={onResubmit}
                className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-sm bg-(--color-accent) px-3 text-xs font-semibold text-(--color-on-accent) hover:opacity-90 disabled:opacity-50"
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                Resubmit for review
              </button>
            )}

          {isOwner &&
            renewalCase?.status === "IN_REVIEW" &&
            allReviewsDone &&
            !renewalCase.recommendation && (
              <button
                type="button"
                onClick={onRecommend}
                className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-sm bg-(--color-primary) px-3 text-xs font-semibold text-(--color-on-primary) hover:opacity-90"
              >
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                Submit recommendation
              </button>
            )}

          {isProcOrAdmin && renewalCase?.status === "IN_REVIEW" && allReviewsDone && (
            <button
              type="button"
              disabled={!canDecideFinal}
              title={
                !canDecideFinal
                  ? "Recommending owner and renewal reviewers cannot record the final decision"
                  : undefined
              }
              onClick={onDecide}
              className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-sm bg-(--color-primary) px-3 text-xs font-semibold text-(--color-on-primary) hover:opacity-90 disabled:cursor-not-allowed disabled:bg-(--color-muted) disabled:text-(--color-muted-foreground)"
            >
              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
              Record final decision
            </button>
          )}

          {(isProcOrAdmin || isOwner) &&
            renewalCase?.status === "DECIDED" &&
            renewalCase.decision !== "RENEW" &&
            !renewalCase.notice_sent_at && (
              <button
                type="button"
                onClick={onRecordNotice}
                className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-sm bg-(--color-accent) px-3 text-xs font-semibold text-(--color-on-accent) hover:opacity-90"
              >
                <Send className="h-3.5 w-3.5" aria-hidden="true" />
                Record notice proof
              </button>
            )}
        </div>
      </div>

      {renewalCase && (
        <div className="mt-3 flex flex-col gap-2 text-xs">
          {(contract.days_to_notice <= 7 || (renewalCase.resubmit_count ?? 0) >= 2) &&
            renewalCase.status !== "DECIDED" && (
              <div
                role="status"
                className="flex items-start gap-2 rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-2.5 py-2 text-(--color-danger-fg)"
              >
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>
                  Urgent escalation: {contract.days_to_notice} day(s) to notice deadline
                  {(renewalCase.resubmit_count ?? 0) >= 2
                    ? ` · resubmitted ${renewalCase.resubmit_count} times`
                    : ""}
                  .
                </span>
              </div>
            )}

          <p className="text-(--color-muted-foreground)">
            <span className="font-semibold text-(--color-foreground)">Reason:</span>{" "}
            {renewalCase.reason}
          </p>

          {renewalCase.reviews.length > 0 && (
            <ul className="flex flex-col gap-1.5">
              {renewalCase.reviews.map((rev) => {
                const todayIso = new Date().toISOString().slice(0, 10);
                const isOverdue =
                  rev.is_overdue ??
                  ((rev.status === "PENDING" || rev.status === "IN_REVIEW") &&
                    rev.due_date != null &&
                    rev.due_date < todayIso);
                return (
                  <li
                    key={rev.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 py-1.5"
                  >
                    <div className="flex flex-col">
                      <span className="font-medium text-(--color-foreground)">
                        {rev.reviewer_role} reviewer
                      </span>
                      {rev.due_date && (
                        <span
                          className={`text-[11px] ${
                            isOverdue
                              ? "font-semibold text-(--color-danger-fg)"
                              : "text-(--color-muted-foreground)"
                          }`}
                        >
                          Due {formatDate(rev.due_date)}
                          {isOverdue ? " · Overdue" : ""}
                        </span>
                      )}
                    </div>
                    <span className="flex items-center gap-1.5 font-semibold">
                      {rev.status === "DONE" ? (
                        <CheckCircle2
                          className="h-3.5 w-3.5 text-(--color-success-fg)"
                          aria-hidden="true"
                        />
                      ) : rev.status === "RETURNED" ? (
                        <AlertTriangle
                          className="h-3.5 w-3.5 text-(--color-destructive)"
                          aria-hidden="true"
                        />
                      ) : (
                        <Clock
                          className="h-3.5 w-3.5 text-(--color-muted-foreground)"
                          aria-hidden="true"
                        />
                      )}
                      {rev.status}
                    </span>
                    {rev.decision_reason && (
                      <span className="w-full text-(--color-destructive)">
                        Return reason: {rev.decision_reason}
                      </span>
                    )}
                  </li>
                );
              })}
            </ul>
          )}

          {renewalCase.resubmit_note && (
            <div className="rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 py-1.5 text-(--color-foreground)">
              <p>
                <span className="font-semibold">Resubmission note:</span>{" "}
                {renewalCase.resubmit_note}
                {renewalCase.proposed_value !== null &&
                renewalCase.proposed_value !== undefined
                  ? ` · Proposed value: ${formatCurrency(
                      renewalCase.proposed_value,
                      renewalCase.proposed_currency ?? contract.currency,
                    )}`
                  : ""}
                {renewalCase.proposed_expiry_date
                  ? ` · Proposed expiry: ${formatDate(renewalCase.proposed_expiry_date)}`
                  : ""}
              </p>
              {renewalCase.last_return_reasons &&
                renewalCase.last_return_reasons.length > 0 && (
                  <p className="mt-1 text-(--color-destructive)">
                    <span className="font-semibold">Previous return reason(s):</span>{" "}
                    {renewalCase.last_return_reasons
                      .map((r) =>
                        r.reviewer_role
                          ? `${r.reviewer_role}: ${r.reason ?? ""}`
                          : (r.reason ?? ""),
                      )
                      .filter(Boolean)
                      .join("; ")}
                  </p>
                )}
            </div>
          )}

          {renewalCase.recommendation && (
            <p className="rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 py-1.5 text-(--color-foreground)">
              <span className="font-semibold">Owner recommendation:</span>{" "}
              {renewalCase.recommendation} — {renewalCase.recommendation_reason}
            </p>
          )}

          {renewalCase.decision && (
            <p className="rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 py-1.5 text-(--color-foreground)">
              <span className="font-semibold">Final decision:</span>{" "}
              {renewalCase.decision} — {renewalCase.decision_reason}
              {renewalCase.new_expiry_date
                ? ` (New expiry: ${formatDate(renewalCase.new_expiry_date)})`
                : ""}
            </p>
          )}

          {renewalCase.notice_sent_at && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 py-1.5">
              <span>
                <span className="font-semibold">Notice sent:</span>{" "}
                {formatDate(renewalCase.notice_sent_at.slice(0, 10))} via{" "}
                {renewalCase.notice_method} ({renewalCase.notice_reference})
              </span>
              <span
                className={
                  renewalCase.notice_on_time
                    ? "rounded-sm bg-(--color-success-bg) px-2 py-0.5 font-semibold text-(--color-success-fg)"
                    : "rounded-sm bg-(--color-warning-bg) px-2 py-0.5 font-semibold text-(--color-warning-fg)"
                }
              >
                {renewalCase.notice_on_time ? "On time" : "Late"}
              </span>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

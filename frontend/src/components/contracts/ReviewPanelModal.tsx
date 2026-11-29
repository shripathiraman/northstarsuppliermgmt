import { AlertTriangle, CheckCircle2, FileText, RotateCcw } from "lucide-react";
import { useState } from "react";
import {
  submitApprovalDecision,
  submitRenewalReviewDecision,
  type Approval,
  type ContractDetail,
  type RenewalCase,
  type RenewalReview,
} from "../../api";
import { formatCurrency, formatDate } from "../../utils/format";
import { FieldError } from "../common/FieldError";
import { ModalShell } from "../common/ModalShell";

interface ReviewPanelModalProps {
  contract: ContractDetail;
  pendingApproval?: Approval;
  pendingRenewalReview?: RenewalReview;
  renewalCase?: RenewalCase;
  onViewSource: (versionId: string) => void;
  onClose: () => void;
  onSubmitted: () => void;
}

export function ReviewPanelModal({
  contract,
  pendingApproval,
  pendingRenewalReview,
  renewalCase,
  onViewSource,
  onClose,
  onSubmitted,
}: ReviewPanelModalProps) {
  const isRenewal = Boolean(pendingRenewalReview && renewalCase);
  const [reason, setReason] = useState("");
  const [reasonError, setReasonError] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [recordedOutcome, setRecordedOutcome] = useState<{
    decision: "DONE" | "RETURNED";
    reason?: string;
  } | null>(null);

  const currentVersion = isRenewal
    ? (contract.latest_version ?? contract.current_version)
    : contract.current_version;
  const reviewVersionId = isRenewal
    ? (pendingRenewalReview?.contract_version_id ?? currentVersion?.id)
    : currentVersion?.id;
  const versionChanged =
    isRenewal &&
    Boolean(
      pendingRenewalReview?.contract_version_id &&
        currentVersion?.id &&
        pendingRenewalReview.contract_version_id !== currentVersion.id,
    );

  const dueDate = isRenewal
    ? formatDate(contract.notice_deadline)
    : formatDate(pendingApproval?.due_date ?? contract.notice_deadline);
  const reviewReason = isRenewal
    ? renewalCase?.reason ?? "Renewal review"
    : currentVersion?.note ?? "Contract approval review";

  async function handleDecision(decision: "DONE" | "RETURNED") {
    setSubmitError(null);
    if (decision === "RETURNED" && !reason.trim()) {
      setReasonError("A reason is required when returning a contract.");
      return;
    }
    setReasonError(null);
    if (!reviewVersionId) {
      setSubmitError("No document version is available to review.");
      return;
    }
    setSubmitting(true);
    try {
      if (isRenewal && renewalCase) {
        await submitRenewalReviewDecision(
          renewalCase.id,
          {
            decision,
            reason: reason.trim() || undefined,
            expected_version_id: reviewVersionId,
          },
          renewalCase.version,
        );
      } else {
        await submitApprovalDecision(
          contract.id,
          decision,
          reason.trim() || undefined,
          reviewVersionId,
          contract.version,
        );
      }
      setRecordedOutcome({ decision, reason: reason.trim() || undefined });
      onSubmitted();
    } catch (err) {
      setSubmitError(
        err instanceof Error ? err.message : "Failed to submit review decision.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <ModalShell
      title={isRenewal ? "Review renewal contract" : "Review contract"}
      onClose={onClose}
      widthClass="max-w-xl"
    >
      <div className="flex flex-col gap-4 overflow-y-auto px-5 py-4 text-sm">
        <dl className="grid grid-cols-2 gap-3 rounded-sm border border-(--color-border) bg-(--color-surface-subtle) p-3">
          <div>
            <dt className="text-xs font-medium text-(--color-muted-foreground)">Supplier</dt>
            <dd className="font-semibold text-(--color-foreground)">
              {contract.supplier.name}
            </dd>
          </div>
          <div>
            <dt className="text-xs font-medium text-(--color-muted-foreground)">Amount</dt>
            <dd className="font-semibold text-(--color-foreground)">
              {formatCurrency(contract.value, contract.currency)}
            </dd>
          </div>
          <div>
            <dt className="text-xs font-medium text-(--color-muted-foreground)">Due date</dt>
            <dd className="font-semibold text-(--color-foreground)">{dueDate}</dd>
          </div>
          <div>
            <dt className="text-xs font-medium text-(--color-muted-foreground)">
              Version under review
            </dt>
            <dd className="flex items-center gap-2 font-semibold text-(--color-foreground)">
              <span>
                {currentVersion
                  ? `v${currentVersion.version_no} (${currentVersion.version_status})`
                  : "No version"}
              </span>
              {reviewVersionId && (
                <button
                  type="button"
                  onClick={() => onViewSource(reviewVersionId)}
                  className="inline-flex cursor-pointer items-center gap-1 text-xs font-semibold text-(--color-accent) underline hover:opacity-80"
                >
                  <FileText className="h-3.5 w-3.5" aria-hidden="true" />
                  View source
                </button>
              )}
            </dd>
          </div>
        </dl>

        <div>
          <p className="text-xs font-medium text-(--color-muted-foreground)">
            Reason for review
          </p>
          <p className="mt-1 rounded-sm border border-(--color-border) bg-(--color-card) p-2.5 text-(--color-foreground)">
            {reviewReason}
          </p>
        </div>

        {versionChanged && (
          <div
            role="status"
            className="flex items-start gap-2 rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) p-3 text-xs text-(--color-warning-fg)"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>
              A newer document version was uploaded since this review was assigned. Reload the
              contract before submitting.
            </span>
          </div>
        )}

        {recordedOutcome ? (
          <div
            role="status"
            className="flex items-start gap-2 rounded-sm border border-(--color-success-border) bg-(--color-success-bg) p-3 text-(--color-success-fg)"
          >
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-semibold">
                Recorded:{" "}
                {recordedOutcome.decision === "DONE" ? "Approved" : "Returned for changes"}
              </p>
              {recordedOutcome.reason && (
                <p className="mt-0.5 text-xs">{recordedOutcome.reason}</p>
              )}
            </div>
          </div>
        ) : (
          <>
            <div>
              <label
                htmlFor="review-decision-reason"
                className="block text-xs font-semibold text-(--color-foreground)"
              >
                Notes / Return reason (required when returning)
              </label>
              <textarea
                id="review-decision-reason"
                rows={3}
                value={reason}
                onChange={(e) => {
                  setReason(e.target.value);
                  if (reasonError) setReasonError(null);
                }}
                placeholder="Enter review notes or the reason for returning..."
                className="mt-1 w-full rounded-sm border border-(--color-border) bg-(--color-card) p-2.5 text-sm text-(--color-foreground) focus-visible:outline-2 focus-visible:outline-(--color-ring)"
              />
              <FieldError id="review-reason-error" message={reasonError} />
            </div>

            {submitError && <FieldError id="review-submit-error" message={submitError} />}

            <div className="flex flex-wrap items-center justify-end gap-2 border-t border-(--color-border) pt-3">
              <button
                type="button"
                onClick={onClose}
                className="inline-flex h-9.5 cursor-pointer items-center rounded-sm border border-(--color-border) bg-(--color-card) px-4 text-sm font-semibold text-(--color-foreground) hover:bg-(--color-surface-subtle)"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={submitting}
                onClick={() => void handleDecision("RETURNED")}
                className="inline-flex h-9.5 cursor-pointer items-center gap-1.5 rounded-sm border border-(--color-destructive) bg-(--color-card) px-4 text-sm font-semibold text-(--color-destructive) hover:bg-(--color-surface-subtle) disabled:cursor-not-allowed disabled:opacity-50"
              >
                <RotateCcw className="h-4 w-4" aria-hidden="true" />
                Return
              </button>
              <button
                type="button"
                disabled={submitting}
                onClick={() => void handleDecision("DONE")}
                className="inline-flex h-9.5 cursor-pointer items-center gap-1.5 rounded-sm bg-(--color-primary) px-4 text-sm font-semibold text-(--color-on-primary) hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                Approve
              </button>
            </div>
          </>
        )}
      </div>
    </ModalShell>
  );
}

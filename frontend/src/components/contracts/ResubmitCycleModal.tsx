import { AlertTriangle, RotateCcw } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import {
  resubmitReviewCycle,
  withRequestConcurrency,
  type ContractDetail,
  type ReviewCycle,
} from "../../api";
import { isStaleVersionError, useStableIdempotencyKey } from "../../utils/concurrency";
import { formatApiError, formatDecisionCategory, formatUserRole } from "../../utils/format";
import { ModalShell } from "../common/ModalShell";

interface ResubmitCycleModalProps {
  contract: ContractDetail;
  cycle: ReviewCycle;
  onClose: () => void;
  onResubmitted: (updated: ReviewCycle) => void;
  onReload: () => void;
}

export function ResubmitCycleModal({
  contract,
  cycle,
  onClose,
  onResubmitted,
  onReload,
}: ResubmitCycleModalProps) {
  const returnedSteps = cycle.steps.filter((s) => s.status === "RETURNED");
  const latestVersionId = contract.latest_version?.id ?? contract.current_version?.id ?? null;
  const hasNewerVersion =
    Boolean(latestVersionId) && latestVersionId !== cycle.contract_version_id;

  const [attachLatestVersion, setAttachLatestVersion] = useState(hasNewerVersion);
  const [responses, setResponses] = useState<Record<string, string>>(() => {
    const initial: Record<string, string> = {};
    for (const step of returnedSteps) {
      initial[step.id] = step.owner_response ?? "";
    }
    return initial;
  });
  const [changeSummary, setChangeSummary] = useState(cycle.change_summary ?? "");
  const [error, setError] = useState<string | null>(null);
  const [isStale, setIsStale] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const submittingRef = useRef(false);
  const idempotency = useStableIdempotencyKey();

  const allReturnedHaveResponse =
    returnedSteps.length > 0 &&
    returnedSteps.every((s) => (responses[s.id] ?? "").trim().length > 0);
  const canProceed = attachLatestVersion || allReturnedHaveResponse;

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (submittingRef.current) return;
    if (!canProceed) {
      setError(
        "Upload a new document version or write a response to every returned reviewer reason.",
      );
      return;
    }
    submittingRef.current = true;
    setSubmitting(true);
    setError(null);
    setIsStale(false);
    try {
      const stepResponses = returnedSteps
        .map((s) => ({ step_id: s.id, owner_response: (responses[s.id] ?? "").trim() }))
        .filter((r) => r.owner_response.length > 0);
      const payload = {
        contract_version_id: attachLatestVersion ? latestVersionId : null,
        step_responses: stepResponses,
        change_summary: changeSummary.trim() || null,
      };
      const key = idempotency.getKeyFor({ cycleId: cycle.id, version: cycle.version, payload });
      const updated = await withRequestConcurrency(
        { idempotencyKey: key, ifMatch: cycle.version },
        () => resubmitReviewCycle(cycle.id, payload, cycle.version),
      );
      idempotency.clearKey();
      onResubmitted(updated);
    } catch (err: unknown) {
      if (isStaleVersionError(err)) {
        setIsStale(true);
        setError("This review cycle was modified by someone else. Reload and try again.");
      } else {
        setError(formatApiError(err, "Unable to resubmit review cycle."));
      }
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  }

  return (
    <ModalShell
      title={`Resubmit cycle · ${contract.contract_ref} (Round ${cycle.current_round + 1})`}
      onClose={onClose}
      widthClass="max-w-xl"
    >
      <form onSubmit={handleSubmit} className="space-y-4 p-5">
        <div className="flex items-start gap-2 rounded-sm border border-(--color-info-border) bg-(--color-info-bg) px-3.5 py-2.5 text-xs text-(--color-foreground)">
          <RotateCcw className="mt-0.5 h-3.5 w-3.5 shrink-0 text-(--color-accent)" aria-hidden="true" />
          <span>
            Resubmitting starts Round {cycle.current_round + 1}. Returned reviewers are re-queued;
            unchanged approved steps stay approved unless a new version or term change affects their area.
          </span>
        </div>

        {error && (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-2 rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-3.5 py-2.5 text-xs text-(--color-danger-fg)"
          >
            <div className="flex items-center gap-2">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>{error}</span>
            </div>
            {isStale && (
              <button
                type="button"
                onClick={onReload}
                className="cursor-pointer rounded-sm border border-(--color-danger-border) bg-(--color-card) px-2.5 py-1 font-semibold"
              >
                Reload
              </button>
            )}
          </div>
        )}

        <div className="rounded-sm border border-(--color-border) bg-(--color-surface-subtle) p-3 text-xs">
          {hasNewerVersion && contract.latest_version ? (
            <label className="flex cursor-pointer items-center gap-2 font-medium text-(--color-foreground)">
              <input
                type="checkbox"
                checked={attachLatestVersion}
                onChange={(e) => setAttachLatestVersion(e.target.checked)}
                className="h-4 w-4 rounded-sm border-(--color-border)"
              />
              Attach new uploaded version v{contract.latest_version.version_no} (
              {contract.latest_version.file_name})
            </label>
          ) : (
            <p className="text-(--color-muted-foreground)">
              No newer document version uploaded yet. Upload a new version from the Documents
              panel or write responses to every returned item below.
            </p>
          )}
        </div>

        {returnedSteps.length > 0 && (
          <div className="space-y-3">
            {returnedSteps.map((step) => (
              <div
                key={step.id}
                className="rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) p-3"
              >
                <div className="text-xs font-semibold text-(--color-warning-fg)">
                  {step.reviewer.full_name} ({formatUserRole(step.role)}) ·{" "}
                  {step.decision_category
                    ? formatDecisionCategory(step.decision_category)
                    : "Returned"}
                </div>
                {step.decision_reason && (
                  <p className="mt-1 text-xs text-(--color-foreground)">
                    Reason: “{step.decision_reason}”
                  </p>
                )}
                <label
                  htmlFor={`owner-response-${step.id}`}
                  className="mt-2 block text-[11px] font-semibold text-(--color-foreground)"
                >
                  Response to {step.reviewer.full_name}
                  {!attachLatestVersion ? " *" : " (optional with new version)"}
                </label>
                <textarea
                  id={`owner-response-${step.id}`}
                  rows={2}
                  maxLength={2000}
                  value={responses[step.id] ?? ""}
                  onChange={(e) =>
                    setResponses((prev) => ({ ...prev, [step.id]: e.target.value }))
                  }
                  placeholder="Explain what was updated or clarify the question..."
                  className="mt-1 w-full rounded-sm border border-(--color-border) bg-(--color-card) p-2 text-xs text-(--color-foreground)"
                />
              </div>
            ))}
          </div>
        )}

        <div>
          <label
            htmlFor="resubmit-summary"
            className="block text-xs font-semibold text-(--color-foreground)"
          >
            Update summary (optional)
          </label>
          <textarea
            id="resubmit-summary"
            rows={2}
            maxLength={2000}
            value={changeSummary}
            onChange={(e) => setChangeSummary(e.target.value)}
            placeholder="Summarize changes made for Round next..."
            className="mt-1 w-full rounded-sm border border-(--color-border) bg-(--color-card) p-2 text-xs text-(--color-foreground)"
          />
        </div>

        <div className="flex justify-end gap-2 border-t border-(--color-border) pt-3">
          <button
            type="button"
            onClick={onClose}
            className="h-9 cursor-pointer rounded-sm border border-(--color-border) bg-(--color-card) px-4 text-xs font-semibold text-(--color-muted-foreground) hover:bg-(--color-surface-subtle) hover:text-(--color-foreground)"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={submitting || !canProceed}
            className="h-9 cursor-pointer rounded-sm bg-(--color-primary) px-4 text-xs font-semibold text-(--color-on-primary) hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {submitting ? "Resubmitting..." : "Resubmit for review"}
          </button>
        </div>
      </form>
    </ModalShell>
  );
}

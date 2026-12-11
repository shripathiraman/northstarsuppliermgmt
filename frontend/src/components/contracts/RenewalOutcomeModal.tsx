import { AlertTriangle, CheckCircle2 } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import {
  recordRenewalOutcome,
  withRequestConcurrency,
  type ContractDetail,
  type RenewalDecision,
  type ReviewCycle,
} from "../../api";
import { isStaleVersionError, useStableIdempotencyKey } from "../../utils/concurrency";
import { formatApiError } from "../../utils/format";
import { ModalShell } from "../common/ModalShell";

interface RenewalOutcomeModalProps {
  contract: ContractDetail;
  cycle: ReviewCycle;
  onClose: () => void;
  onSaved: (updated: ReviewCycle) => void;
  onReload: () => void;
}

export function RenewalOutcomeModal({
  contract,
  cycle,
  onClose,
  onSaved,
  onReload,
}: RenewalOutcomeModalProps) {
  const [decision, setDecision] = useState<RenewalDecision>("RENEW");
  const [reason, setReason] = useState("");
  const [newExpiryDate, setNewExpiryDate] = useState(
    cycle.proposed_expiry_date ?? contract.expiry_date,
  );
  const [newNoticeDays, setNewNoticeDays] = useState(
    String(cycle.proposed_notice_period_days ?? contract.notice_period_days),
  );
  const [error, setError] = useState<string | null>(null);
  const [isStale, setIsStale] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const submittingRef = useRef(false);
  const idempotency = useStableIdempotencyKey();

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (submittingRef.current) return;
    if (reason.trim().length < 3) {
      setError("Provide a decision rationale (at least 3 characters).");
      return;
    }
    submittingRef.current = true;
    setSubmitting(true);
    setError(null);
    setIsStale(false);
    try {
      const payload = {
        decision,
        reason: reason.trim(),
        new_expiry_date: decision === "RENEW" && newExpiryDate ? newExpiryDate : null,
        new_notice_period_days:
          decision === "RENEW" && newNoticeDays ? Number(newNoticeDays) : null,
      };
      const key = idempotency.getKeyFor({ cycleId: cycle.id, version: cycle.version, payload });
      const updated = await withRequestConcurrency(
        { idempotencyKey: key, ifMatch: cycle.version },
        () => recordRenewalOutcome(cycle.id, payload, cycle.version),
      );
      idempotency.clearKey();
      onSaved(updated);
    } catch (err: unknown) {
      if (isStaleVersionError(err)) {
        setIsStale(true);
        setError("This cycle was modified by someone else. Reload and try again.");
      } else {
        setError(formatApiError(err, "Unable to record renewal outcome."));
      }
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  }

  return (
    <ModalShell
      title={`Record renewal outcome · ${contract.contract_ref}`}
      onClose={onClose}
      widthClass="max-w-lg"
    >
      <form onSubmit={handleSubmit} className="space-y-4 p-5">
        <div className="flex items-start gap-2 rounded-sm border border-(--color-success-border) bg-(--color-success-bg) px-3.5 py-2.5 text-xs text-(--color-success-fg)">
          <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>
            All required reviewers have approved this renewal cycle. Record the commercial
            outcome; notice proof can be captured afterward if required.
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

        <div>
          <label
            htmlFor="renewal-outcome-select"
            className="block text-xs font-semibold text-(--color-foreground)"
          >
            Outcome *
          </label>
          <select
            id="renewal-outcome-select"
            value={decision}
            onChange={(e) => setDecision(e.target.value as RenewalDecision)}
            className="mt-1 h-9.5 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-3 text-sm text-(--color-foreground)"
          >
            <option value="RENEW">Renew contract</option>
            <option value="RENEGOTIATE">Renegotiate terms</option>
            <option value="TERMINATE">Terminate at expiry</option>
          </select>
        </div>

        {decision === "RENEW" && (
          <div className="grid gap-3 rounded-sm border border-(--color-border) bg-(--color-surface-subtle) p-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor="renewal-new-expiry"
                className="block text-[11px] font-semibold text-(--color-muted-foreground)"
              >
                New expiry date
              </label>
              <input
                id="renewal-new-expiry"
                type="date"
                value={newExpiryDate}
                onChange={(e) => setNewExpiryDate(e.target.value)}
                className="mt-1 h-9 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 text-xs text-(--color-foreground)"
              />
            </div>
            <div>
              <label
                htmlFor="renewal-new-notice"
                className="block text-[11px] font-semibold text-(--color-muted-foreground)"
              >
                New notice period (days)
              </label>
              <input
                id="renewal-new-notice"
                type="number"
                min={0}
                max={730}
                value={newNoticeDays}
                onChange={(e) => setNewNoticeDays(e.target.value)}
                className="mt-1 h-9 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 text-xs text-(--color-foreground)"
              />
            </div>
          </div>
        )}

        <div>
          <label
            htmlFor="renewal-outcome-reason"
            className="block text-xs font-semibold text-(--color-foreground)"
          >
            Outcome rationale *
          </label>
          <textarea
            id="renewal-outcome-reason"
            rows={3}
            maxLength={2000}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Summarize commercial decision..."
            className="mt-1 w-full rounded-sm border border-(--color-border) bg-(--color-card) p-2.5 text-xs text-(--color-foreground)"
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
            disabled={submitting}
            className="h-9 cursor-pointer rounded-sm bg-(--color-primary) px-4 text-xs font-semibold text-(--color-on-primary) hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {submitting ? "Saving..." : "Save outcome"}
          </button>
        </div>
      </form>
    </ModalShell>
  );
}

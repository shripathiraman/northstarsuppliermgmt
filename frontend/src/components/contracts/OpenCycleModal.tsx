import { AlertTriangle, FileEdit } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import {
  createReviewCycle,
  withRequestConcurrency,
  type ContractDetail,
  type ReviewCycle,
  type ReviewCyclePurpose,
} from "../../api";
import { useStableIdempotencyKey } from "../../utils/concurrency";
import { formatApiError, formatCyclePurpose } from "../../utils/format";
import { ModalShell } from "../common/ModalShell";

interface OpenCycleModalProps {
  contract: ContractDetail;
  defaultPurpose: ReviewCyclePurpose;
  onClose: () => void;
  onCreated: (cycle: ReviewCycle) => void;
}

export function OpenCycleModal({
  contract,
  defaultPurpose,
  onClose,
  onCreated,
}: OpenCycleModalProps) {
  const allowedPurposes: ReviewCyclePurpose[] =
    contract.status === "DRAFT"
      ? ["INITIAL_APPROVAL"]
      : ["AMENDMENT", "RENEWAL"];

  const [purpose, setPurpose] = useState<ReviewCyclePurpose>(
    allowedPurposes.includes(defaultPurpose) ? defaultPurpose : allowedPurposes[0],
  );
  const [proposedValue, setProposedValue] = useState(
    contract.value !== null && contract.value !== undefined ? String(contract.value) : "",
  );
  const [proposedCurrency, setProposedCurrency] = useState(contract.currency ?? "EUR");
  const [proposedExpiryDate, setProposedExpiryDate] = useState(contract.expiry_date);
  const [proposedNoticeDays, setProposedNoticeDays] = useState(String(contract.notice_period_days));
  const [proposedUplift, setProposedUplift] = useState(contract.uplift ?? "");
  const [proposedAutoRenewal, setProposedAutoRenewal] = useState(Boolean(contract.auto_renewal));
  const [changeSummary, setChangeSummary] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const submittingRef = useRef(false);
  const idempotency = useStableIdempotencyKey();

  const isTermEditablePurpose = purpose === "AMENDMENT" || purpose === "RENEWAL";

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (submittingRef.current) return;
    submittingRef.current = true;
    setSubmitting(true);
    setError(null);
    try {
      const payload = {
        contract_id: contract.id,
        purpose,
        contract_version_id: contract.latest_version?.id ?? contract.current_version?.id ?? null,
        ...(isTermEditablePurpose
          ? {
              proposed_value: proposedValue.trim() === "" ? null : Number(proposedValue),
              proposed_currency: proposedCurrency.trim() ? proposedCurrency.trim().toUpperCase() : null,
              proposed_expiry_date: proposedExpiryDate || null,
              proposed_notice_period_days: proposedNoticeDays ? Number(proposedNoticeDays) : null,
              proposed_uplift: proposedUplift.trim() || null,
              proposed_auto_renewal: proposedAutoRenewal,
              change_summary: changeSummary.trim() || null,
            }
          : {}),
      };
      const key = idempotency.getKeyFor(payload);
      const created = await withRequestConcurrency(
        { idempotencyKey: key },
        () => createReviewCycle(payload),
      );
      idempotency.clearKey();
      onCreated(created);
    } catch (err: unknown) {
      setError(formatApiError(err, "Unable to open review cycle."));
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  }

  return (
    <ModalShell
      title={`Open review cycle · ${contract.contract_ref}`}
      onClose={onClose}
      widthClass="max-w-xl"
    >
      <form onSubmit={handleSubmit} className="space-y-4 p-5">
        <div className="flex items-start gap-2 rounded-sm border border-(--color-info-border) bg-(--color-info-bg) px-3.5 py-2.5 text-xs text-(--color-foreground)">
          <FileEdit className="mt-0.5 h-3.5 w-3.5 shrink-0 text-(--color-accent)" aria-hidden="true" />
          <span>
            Opening a cycle starts in <strong>Open</strong> state. Reviewers are only notified
            once you assign required steps and click <strong>Submit for review</strong>.
          </span>
        </div>

        {error && (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-3.5 py-2.5 text-xs text-(--color-danger-fg)"
          >
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        <div>
          <label
            htmlFor="open-cycle-purpose"
            className="block text-xs font-semibold text-(--color-foreground)"
          >
            Cycle purpose
          </label>
          <select
            id="open-cycle-purpose"
            value={purpose}
            onChange={(e) => setPurpose(e.target.value as ReviewCyclePurpose)}
            className="mt-1 h-9.5 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-3 text-sm text-(--color-foreground)"
          >
            {allowedPurposes.map((p) => (
              <option key={p} value={p}>
                {formatCyclePurpose(p)}
              </option>
            ))}
          </select>
        </div>

        {isTermEditablePurpose && (
          <div className="space-y-3 rounded-sm border border-(--color-border) bg-(--color-surface-subtle) p-3.5">
            <div className="text-xs font-semibold text-(--color-foreground)">
              Proposed terms for this {formatCyclePurpose(purpose).toLowerCase()}
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="cycle-proposed-value"
                  className="block text-[11px] font-semibold text-(--color-muted-foreground)"
                >
                  Proposed value
                </label>
                <input
                  id="cycle-proposed-value"
                  type="number"
                  min={0}
                  step="0.01"
                  value={proposedValue}
                  onChange={(e) => setProposedValue(e.target.value)}
                  className="mt-1 h-9 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 text-xs text-(--color-foreground)"
                />
              </div>
              <div>
                <label
                  htmlFor="cycle-proposed-currency"
                  className="block text-[11px] font-semibold text-(--color-muted-foreground)"
                >
                  Currency (ISO 4217)
                </label>
                <input
                  id="cycle-proposed-currency"
                  type="text"
                  maxLength={3}
                  value={proposedCurrency}
                  onChange={(e) => setProposedCurrency(e.target.value.toUpperCase())}
                  className="mt-1 h-9 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 text-xs uppercase text-(--color-foreground)"
                />
              </div>
              <div>
                <label
                  htmlFor="cycle-proposed-expiry"
                  className="block text-[11px] font-semibold text-(--color-muted-foreground)"
                >
                  Proposed expiry date
                </label>
                <input
                  id="cycle-proposed-expiry"
                  type="date"
                  value={proposedExpiryDate}
                  onChange={(e) => setProposedExpiryDate(e.target.value)}
                  className="mt-1 h-9 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 text-xs text-(--color-foreground)"
                />
              </div>
              <div>
                <label
                  htmlFor="cycle-proposed-notice"
                  className="block text-[11px] font-semibold text-(--color-muted-foreground)"
                >
                  Proposed notice period (days)
                </label>
                <input
                  id="cycle-proposed-notice"
                  type="number"
                  min={0}
                  max={730}
                  value={proposedNoticeDays}
                  onChange={(e) => setProposedNoticeDays(e.target.value)}
                  className="mt-1 h-9 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 text-xs text-(--color-foreground)"
                />
              </div>
              <div>
                <label
                  htmlFor="cycle-proposed-uplift"
                  className="block text-[11px] font-semibold text-(--color-muted-foreground)"
                >
                  Proposed uplift / indexation
                </label>
                <input
                  id="cycle-proposed-uplift"
                  type="text"
                  maxLength={100}
                  value={proposedUplift}
                  onChange={(e) => setProposedUplift(e.target.value)}
                  placeholder="e.g. CPI capped at 3%"
                  className="mt-1 h-9 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 text-xs text-(--color-foreground)"
                />
              </div>
              <label className="mt-5 inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-(--color-foreground)">
                <input
                  type="checkbox"
                  checked={proposedAutoRenewal}
                  onChange={(e) => setProposedAutoRenewal(e.target.checked)}
                  className="h-4 w-4 rounded-sm border-(--color-border)"
                />
                Auto-renewal enabled
              </label>
            </div>
            <div>
              <label
                htmlFor="cycle-change-summary"
                className="block text-[11px] font-semibold text-(--color-muted-foreground)"
              >
                Summary of changes
              </label>
              <textarea
                id="cycle-change-summary"
                rows={2}
                maxLength={2000}
                value={changeSummary}
                onChange={(e) => setChangeSummary(e.target.value)}
                placeholder="Describe what changed for reviewers..."
                className="mt-1 w-full rounded-sm border border-(--color-border) bg-(--color-card) p-2.5 text-xs text-(--color-foreground)"
              />
            </div>
          </div>
        )}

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
            {submitting ? "Opening..." : "Open review cycle"}
          </button>
        </div>
      </form>
    </ModalShell>
  );
}

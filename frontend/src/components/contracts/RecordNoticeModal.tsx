import { AlertTriangle, MailCheck } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import {
  recordReviewNotice,
  withRequestConcurrency,
  type ContractDetail,
  type NoticeMethod,
  type ReviewCycle,
} from "../../api";
import { isStaleVersionError, useStableIdempotencyKey } from "../../utils/concurrency";
import { formatApiError } from "../../utils/format";
import { ModalShell } from "../common/ModalShell";

interface RecordNoticeModalProps {
  contract: ContractDetail;
  cycle: ReviewCycle;
  onClose: () => void;
  onSaved: (updated: ReviewCycle) => void;
  onReload: () => void;
}

export function RecordNoticeModal({
  contract,
  cycle,
  onClose,
  onSaved,
  onReload,
}: RecordNoticeModalProps) {
  const [sentDate, setSentDate] = useState(new Date().toISOString().slice(0, 10));
  const [method, setMethod] = useState<NoticeMethod>("EMAIL");
  const [reference, setReference] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isStale, setIsStale] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const submittingRef = useRef(false);
  const idempotency = useStableIdempotencyKey();

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (submittingRef.current) return;
    if (!sentDate || !reference.trim()) {
      setError("Notice sent date and reference are required.");
      return;
    }
    submittingRef.current = true;
    setSubmitting(true);
    setError(null);
    setIsStale(false);
    try {
      const payload = {
        sent_at: `${sentDate}T12:00:00Z`,
        method,
        reference: reference.trim(),
      };
      const key = idempotency.getKeyFor({ cycleId: cycle.id, version: cycle.version, payload });
      const updated = await withRequestConcurrency(
        { idempotencyKey: key, ifMatch: cycle.version },
        () => recordReviewNotice(cycle.id, payload, cycle.version),
      );
      idempotency.clearKey();
      onSaved(updated);
    } catch (err: unknown) {
      if (isStaleVersionError(err)) {
        setIsStale(true);
        setError("This cycle was modified by someone else. Reload and try again.");
      } else {
        setError(formatApiError(err, "Unable to record notice proof."));
      }
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  }

  return (
    <ModalShell
      title={`Record notice proof · ${contract.contract_ref}`}
      onClose={onClose}
      widthClass="max-w-md"
    >
      <form onSubmit={handleSubmit} className="space-y-4 p-5">
        <div className="flex items-start gap-2 rounded-sm border border-(--color-info-border) bg-(--color-info-bg) px-3.5 py-2.5 text-xs text-(--color-foreground)">
          <MailCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-(--color-accent)" aria-hidden="true" />
          <span>
            Capture proof that notice was sent to {contract.supplier.name}. Dates on or before{" "}
            <strong>{contract.notice_deadline}</strong> mark the notice on time.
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
            htmlFor="notice-sent-date"
            className="block text-xs font-semibold text-(--color-foreground)"
          >
            Notice sent date *
          </label>
          <input
            id="notice-sent-date"
            type="date"
            value={sentDate}
            onChange={(e) => setSentDate(e.target.value)}
            className="mt-1 h-9.5 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-3 text-sm text-(--color-foreground)"
          />
        </div>

        <div>
          <label
            htmlFor="notice-method"
            className="block text-xs font-semibold text-(--color-foreground)"
          >
            Delivery method *
          </label>
          <select
            id="notice-method"
            value={method}
            onChange={(e) => setMethod(e.target.value as NoticeMethod)}
            className="mt-1 h-9.5 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-3 text-sm text-(--color-foreground)"
          >
            <option value="EMAIL">Email</option>
            <option value="REGISTERED_LETTER">Registered letter</option>
            <option value="PORTAL">Supplier portal</option>
            <option value="OTHER">Other</option>
          </select>
        </div>

        <div>
          <label
            htmlFor="notice-reference"
            className="block text-xs font-semibold text-(--color-foreground)"
          >
            Proof reference / message ID *
          </label>
          <input
            id="notice-reference"
            type="text"
            maxLength={200}
            value={reference}
            onChange={(e) => setReference(e.target.value)}
            placeholder="e.g. MSG-2026-1129-APEX"
            className="mt-1 h-9.5 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-3 text-sm text-(--color-foreground)"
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
            {submitting ? "Saving..." : "Save proof"}
          </button>
        </div>
      </form>
    </ModalShell>
  );
}

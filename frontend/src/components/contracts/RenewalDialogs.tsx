import { useQuery } from "@tanstack/react-query";
import { AlertTriangle } from "lucide-react";
import { useState } from "react";
import {
  assignRenewalReviewers,
  fetchUsers,
  recordRenewalNotice,
  resubmitRenewal,
  startRenewal,
  submitRenewalDecision,
  submitRenewalRecommendation,
  type ApproverRole,
  type ContractDetail,
  type NoticeMethod,
  type RenewalCase,
  type RenewalDecision,
} from "../../api";
import { CURRENCY_SELECT_OPTIONS, isValidIso4217Currency } from "../../utils/currencies";
import { formatCurrency } from "../../utils/format";
import { FieldError } from "../common/FieldError";
import { ModalShell } from "../common/ModalShell";

const INPUT_CLASS =
  "mt-1 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-3 py-2 text-sm text-(--color-foreground) focus-visible:outline-2 focus-visible:outline-(--color-ring)";
const PRIMARY_BTN =
  "inline-flex h-9.5 cursor-pointer items-center rounded-sm bg-(--color-primary) px-4 text-sm font-semibold text-(--color-on-primary) hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50";
const SECONDARY_BTN =
  "inline-flex h-9.5 cursor-pointer items-center rounded-sm border border-(--color-border) bg-(--color-card) px-4 text-sm font-semibold text-(--color-foreground) hover:bg-(--color-surface-subtle)";

interface BaseDialogProps {
  onClose: () => void;
  onSuccess: () => void;
}

export function StartRenewalModal({
  contract,
  onClose,
  onSuccess,
}: BaseDialogProps & { contract: ContractDetail }) {
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!reason.trim()) {
      setError("Please enter a reason to start the renewal.");
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      await startRenewal(contract.id, reason, contract.version ?? 1);
      onSuccess();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to start renewal.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <ModalShell title="Start renewal" onClose={onClose} widthClass="max-w-md">
      <form onSubmit={(e) => void handleSubmit(e)} className="flex flex-col gap-4 p-5 text-sm">
        {contract.next_action && (
          <div
            role="status"
            className="flex items-start gap-2 rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) p-3 text-xs text-(--color-warning-fg)"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div>
              Starting a renewal will replace the current next action (
              <strong>{contract.next_action.text}</strong>
              {contract.next_action.owner
                ? ` · ${contract.next_action.owner.full_name}`
                : ""}
              ). The previous next action will be preserved in the audit log.
            </div>
          </div>
        )}
        <div>
          <label htmlFor="start-renewal-reason" className="block text-xs font-semibold">
            Reason for renewal review
          </label>
          <textarea
            id="start-renewal-reason"
            rows={3}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="e.g., 60-day notice window approaching; review managed support terms"
            className={INPUT_CLASS}
          />
          <FieldError id="start-renewal-error" message={error} />
        </div>
        <div className="flex justify-end gap-2 border-t border-(--color-border) pt-3">
          <button type="button" onClick={onClose} className={SECONDARY_BTN}>
            Cancel
          </button>
          <button type="submit" disabled={submitting} className={PRIMARY_BTN}>
            {submitting ? "Starting..." : "Start renewal"}
          </button>
        </div>
      </form>
    </ModalShell>
  );
}

export function AssignRenewalReviewersModal({
  contract,
  renewalCase,
  onClose,
  onSuccess,
}: BaseDialogProps & { contract: ContractDetail; renewalCase: RenewalCase }) {
  const usersQuery = useQuery({
    queryKey: ["users", "renewal-reviewers"],
    queryFn: () => fetchUsers(),
  });

  const eligibleUsers = (usersQuery.data ?? []).filter(
    (u) =>
      u.id !== contract.owner.id &&
      u.id !== renewalCase.started_by &&
      ["PROCUREMENT", "LEGAL", "FINANCE", "SECURITY"].includes(u.role),
  );

  const todayIso = new Date().toISOString().slice(0, 10);
  const [selected, setSelected] = useState<
    Array<{ user_id: string; role: ApproverRole; due_date?: string }>
  >(() =>
    renewalCase.reviews.map((r) => ({
      user_id: r.reviewer_user_id,
      role: r.reviewer_role,
      due_date: r.due_date ?? undefined,
    })),
  );
  const [dueDate, setDueDate] = useState(
    renewalCase.reviews.find((r) => r.due_date)?.due_date ??
      (contract.notice_deadline >= todayIso ? contract.notice_deadline : todayIso),
  );
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  function toggleUser(userId: string, role: ApproverRole) {
    setSelected((prev) =>
      prev.some((p) => p.user_id === userId)
        ? prev.filter((p) => p.user_id !== userId)
        : [...prev, { user_id: userId, role }],
    );
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (selected.length === 0) {
      setError("Select at least one reviewer.");
      return;
    }
    if (!selected.some((r) => r.role === "FINANCE" || r.role === "LEGAL")) {
      setError("At least one FINANCE or LEGAL reviewer is required.");
      return;
    }
    if (dueDate && dueDate < todayIso) {
      setError("Reviewer due date cannot be in the past.");
      return;
    }
    if (dueDate && contract.notice_deadline >= todayIso && dueDate > contract.notice_deadline) {
      setError("Reviewer due date cannot be after the contract notice deadline.");
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      await assignRenewalReviewers(
        renewalCase.id,
        selected.map((s, idx) => ({
          ...s,
          sequence: idx + 1,
          due_date: dueDate || undefined,
        })),
        renewalCase.version,
      );
      onSuccess();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to assign reviewers.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <ModalShell title="Assign renewal reviewers" onClose={onClose} widthClass="max-w-md">
      <form onSubmit={(e) => void handleSubmit(e)} className="flex flex-col gap-4 p-5 text-sm">
        <p className="text-xs text-(--color-muted-foreground)">
          Select reviewers for this renewal (at least one Finance or Legal; owner and starter
          are excluded).
        </p>
        <div className="flex max-h-56 flex-col gap-2 overflow-y-auto">
          {eligibleUsers.map((u) => {
            const checked = selected.some((s) => s.user_id === u.id);
            return (
              <label
                key={u.id}
                className="flex cursor-pointer items-center justify-between rounded-sm border border-(--color-border) px-3 py-2 hover:bg-(--color-surface-subtle)"
              >
                <span className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => toggleUser(u.id, u.role as ApproverRole)}
                  />
                  <span className="font-medium">{u.full_name}</span>
                </span>
                <span className="text-xs text-(--color-muted-foreground)">{u.role}</span>
              </label>
            );
          })}
        </div>
        <FieldError id="assign-reviewers-error" message={error} />
        <div>
          <label htmlFor="assign-reviewers-due" className="block text-xs font-semibold">
            Review due date
          </label>
          <input
            id="assign-reviewers-due"
            type="date"
            min={todayIso}
            max={contract.notice_deadline >= todayIso ? contract.notice_deadline : undefined}
            value={dueDate}
            onChange={(e) => setDueDate(e.target.value)}
            className={INPUT_CLASS}
          />
        </div>
        <div className="flex justify-end gap-2 border-t border-(--color-border) pt-3">
          <button type="button" onClick={onClose} className={SECONDARY_BTN}>
            Cancel
          </button>
          <button type="submit" disabled={submitting} className={PRIMARY_BTN}>
            {submitting ? "Saving..." : "Assign reviewers"}
          </button>
        </div>
      </form>
    </ModalShell>
  );
}

export function RecommendationModal({
  renewalCase,
  onClose,
  onSuccess,
}: BaseDialogProps & { renewalCase: RenewalCase }) {
  const [recommendation, setRecommendation] = useState<RenewalDecision>("RENEW");
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!reason.trim()) {
      setError("Please enter a recommendation reason.");
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      await submitRenewalRecommendation(
        renewalCase.id,
        { recommendation, reason },
        renewalCase.version,
      );
      onSuccess();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to submit recommendation.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <ModalShell title="Submit owner recommendation" onClose={onClose} widthClass="max-w-md">
      <form onSubmit={(e) => void handleSubmit(e)} className="flex flex-col gap-4 p-5 text-sm">
        <div>
          <label htmlFor="rec-choice" className="block text-xs font-semibold">
            Recommendation
          </label>
          <select
            id="rec-choice"
            value={recommendation}
            onChange={(e) => setRecommendation(e.target.value as RenewalDecision)}
            className={INPUT_CLASS}
          >
            <option value="RENEW">Renew</option>
            <option value="RENEGOTIATE">Renegotiate</option>
            <option value="TERMINATE">Terminate</option>
          </select>
        </div>
        <div>
          <label htmlFor="rec-reason" className="block text-xs font-semibold">
            Reason
          </label>
          <textarea
            id="rec-reason"
            rows={3}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            className={INPUT_CLASS}
          />
        </div>
        <FieldError id="rec-error" message={error} />
        <div className="flex justify-end gap-2 border-t border-(--color-border) pt-3">
          <button type="button" onClick={onClose} className={SECONDARY_BTN}>
            Cancel
          </button>
          <button type="submit" disabled={submitting} className={PRIMARY_BTN}>
            {submitting ? "Submitting..." : "Submit recommendation"}
          </button>
        </div>
      </form>
    </ModalShell>
  );
}

export function FinalDecisionModal({
  contract,
  renewalCase,
  onClose,
  onSuccess,
}: BaseDialogProps & { contract: ContractDetail; renewalCase: RenewalCase }) {
  const [decision, setDecision] = useState<RenewalDecision>(
    renewalCase.recommendation ?? "RENEW",
  );
  const [reason, setReason] = useState("");
  const [newExpiry, setNewExpiry] = useState(renewalCase.proposed_expiry_date ?? "");
  const [newNoticeDays, setNewNoticeDays] = useState(
    String(renewalCase.proposed_notice_period_days ?? contract.notice_period_days),
  );
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!reason.trim()) {
      setError("Please enter a decision reason.");
      return;
    }
    if (decision === "RENEW" && (!newExpiry || newExpiry <= contract.expiry_date)) {
      setError(`New expiry date must be after ${contract.expiry_date}.`);
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      await submitRenewalDecision(
        renewalCase.id,
        {
          decision,
          reason,
          new_expiry_date: decision === "RENEW" ? newExpiry : undefined,
          new_notice_period_days:
            decision === "RENEW" && newNoticeDays ? Number(newNoticeDays) : undefined,
        },
        renewalCase.version,
      );
      onSuccess();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to record decision.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <ModalShell title="Record final renewal decision" onClose={onClose} widthClass="max-w-md">
      <form onSubmit={(e) => void handleSubmit(e)} className="flex flex-col gap-4 p-5 text-sm">
        <div>
          <label htmlFor="final-decision" className="block text-xs font-semibold">
            Final decision
          </label>
          <select
            id="final-decision"
            value={decision}
            onChange={(e) => setDecision(e.target.value as RenewalDecision)}
            className={INPUT_CLASS}
          >
            <option value="RENEW">Renew</option>
            <option value="RENEGOTIATE">Renegotiate</option>
            <option value="TERMINATE">Terminate</option>
          </select>
        </div>

        {decision === "RENEW" && (
          <>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="new-expiry-date" className="block text-xs font-semibold">
                  New expiry date
                </label>
                <input
                  id="new-expiry-date"
                  type="date"
                  value={newExpiry}
                  onChange={(e) => setNewExpiry(e.target.value)}
                  className={INPUT_CLASS}
                />
              </div>
              <div>
                <label htmlFor="new-notice-days" className="block text-xs font-semibold">
                  Notice period (days)
                </label>
                <input
                  id="new-notice-days"
                  type="number"
                  min={0}
                  value={newNoticeDays}
                  onChange={(e) => setNewNoticeDays(e.target.value)}
                  className={INPUT_CLASS}
                />
              </div>
            </div>
            {renewalCase.proposed_value !== null &&
              renewalCase.proposed_value !== undefined && (
                <p className="rounded-sm border border-(--color-info-border) bg-(--color-info-bg) px-3 py-2 text-xs text-(--color-info-fg)">
                  Proposed amended value{" "}
                  <span className="font-semibold">
                    {formatCurrency(
                      renewalCase.proposed_value,
                      renewalCase.proposed_currency ?? contract.currency,
                    )}
                  </span>{" "}
                  will be applied when Renew is recorded.
                </p>
              )}
          </>
        )}

        {decision === "TERMINATE" && (
          <div
            role="status"
            className="flex items-start gap-2 rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) p-3 text-xs text-(--color-warning-fg)"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>
              The contract will remain ACTIVE until termination notice proof is recorded in the
              notice step.
            </span>
          </div>
        )}

        <div>
          <label htmlFor="final-decision-reason" className="block text-xs font-semibold">
            Decision rationale
          </label>
          <textarea
            id="final-decision-reason"
            rows={3}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            className={INPUT_CLASS}
          />
        </div>
        <FieldError id="final-decision-error" message={error} />
        <div className="flex justify-end gap-2 border-t border-(--color-border) pt-3">
          <button type="button" onClick={onClose} className={SECONDARY_BTN}>
            Cancel
          </button>
          <button type="submit" disabled={submitting} className={PRIMARY_BTN}>
            {submitting ? "Recording..." : "Record decision"}
          </button>
        </div>
      </form>
    </ModalShell>
  );
}

export function NoticeProofModal({
  renewalCase,
  onClose,
  onSuccess,
}: BaseDialogProps & { renewalCase: RenewalCase }) {
  const todayLocalIso = new Date().toLocaleDateString("en-CA");
  const [sentAt, setSentAt] = useState(todayLocalIso);
  const [method, setMethod] = useState<NoticeMethod>("EMAIL");
  const [reference, setReference] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!sentAt || !reference.trim()) {
      setError("Sent date and reference are required.");
      return;
    }
    if (sentAt > todayLocalIso) {
      setError("Notice sent date cannot be in the future.");
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      await recordRenewalNotice(
        renewalCase.id,
        {
          sent_at: `${sentAt}T10:00:00Z`,
          method,
          reference,
        },
        renewalCase.version,
      );
      onSuccess();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to record notice proof.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <ModalShell title="Record notice-sent proof" onClose={onClose} widthClass="max-w-md">
      <form onSubmit={(e) => void handleSubmit(e)} className="flex flex-col gap-4 p-5 text-sm">
        <div>
          <label htmlFor="notice-sent-date" className="block text-xs font-semibold">
            Date sent
          </label>
          <input
            id="notice-sent-date"
            type="date"
            max={todayLocalIso}
            value={sentAt}
            onChange={(e) => setSentAt(e.target.value)}
            className={INPUT_CLASS}
          />
        </div>
        <div>
          <label htmlFor="notice-method" className="block text-xs font-semibold">
            Method
          </label>
          <select
            id="notice-method"
            value={method}
            onChange={(e) => setMethod(e.target.value as NoticeMethod)}
            className={INPUT_CLASS}
          >
            <option value="EMAIL">Email</option>
            <option value="LETTER">Letter</option>
            <option value="PORTAL">Portal</option>
          </select>
        </div>
        <div>
          <label htmlFor="notice-reference" className="block text-xs font-semibold">
            Reference / confirmation ID
          </label>
          <input
            id="notice-reference"
            type="text"
            value={reference}
            onChange={(e) => setReference(e.target.value)}
            placeholder="e.g., TERM-C8-2026-001"
            className={INPUT_CLASS}
          />
        </div>
        <FieldError id="notice-error" message={error} />
        <div className="flex justify-end gap-2 border-t border-(--color-border) pt-3">
          <button type="button" onClick={onClose} className={SECONDARY_BTN}>
            Cancel
          </button>
          <button type="submit" disabled={submitting} className={PRIMARY_BTN}>
            {submitting ? "Saving..." : "Record notice proof"}
          </button>
        </div>
      </form>
    </ModalShell>
  );
}

export function ResubmitRenewalModal({
  contract,
  renewalCase,
  onClose,
  onSuccess,
}: BaseDialogProps & { contract: ContractDetail; renewalCase: RenewalCase }) {
  const latestVersionNo =
    contract.latest_version?.version_no ?? contract.current_version?.version_no ?? 0;
  const newVersionUploaded =
    renewalCase.returned_at_version_no !== null &&
    renewalCase.returned_at_version_no !== undefined
      ? latestVersionNo > renewalCase.returned_at_version_no
      : false;

  const returnedReviews = renewalCase.reviews.filter(
    (r) => r.status === "RETURNED" && r.decision_reason,
  );

  const [note, setNote] = useState("");
  const [proposedValue, setProposedValue] = useState(
    renewalCase.proposed_value !== null && renewalCase.proposed_value !== undefined
      ? String(renewalCase.proposed_value)
      : contract.value !== null && contract.value !== undefined
        ? String(contract.value)
        : "",
  );
  const [proposedCurrency, setProposedCurrency] = useState(
    renewalCase.proposed_currency ?? contract.currency ?? "EUR",
  );
  const [proposedExpiry, setProposedExpiry] = useState(
    renewalCase.proposed_expiry_date ?? "",
  );
  const [proposedNoticeDays, setProposedNoticeDays] = useState(
    String(renewalCase.proposed_notice_period_days ?? contract.notice_period_days),
  );
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!note.trim()) {
      setError("Please enter a response note explaining what changed.");
      return;
    }
    if (proposedExpiry && proposedExpiry <= contract.expiry_date) {
      setError(`Proposed expiry date must be after ${contract.expiry_date}.`);
      return;
    }
    if (
      proposedValue.trim() !== "" &&
      (!proposedCurrency.trim() || !isValidIso4217Currency(proposedCurrency))
    ) {
      setError("Currency must be a valid ISO 4217 code (e.g. EUR, USD, GBP).");
      return;
    }
    const parsedValue =
      proposedValue.trim() !== "" ? Number(proposedValue) : undefined;
    const parsedNotice =
      proposedNoticeDays.trim() !== "" ? Number(proposedNoticeDays) : undefined;
    const baseValue = renewalCase.proposed_value ?? contract.value ?? undefined;
    const baseCurrency = renewalCase.proposed_currency ?? contract.currency ?? "EUR";
    const baseNotice =
      renewalCase.proposed_notice_period_days ?? contract.notice_period_days;
    const termsChanged =
      (parsedValue !== undefined && !Number.isNaN(parsedValue) && parsedValue !== baseValue) ||
      (parsedValue !== undefined && proposedCurrency !== baseCurrency) ||
      (proposedExpiry !== "" && proposedExpiry !== (renewalCase.proposed_expiry_date ?? "")) ||
      (parsedNotice !== undefined && !Number.isNaN(parsedNotice) && parsedNotice !== baseNotice);
    if (!newVersionUploaded && !termsChanged) {
      setError(
        "Upload a new document version or update at least one proposed renewal term before resubmitting.",
      );
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      await resubmitRenewal(
        renewalCase.id,
        {
          note,
          proposed_value:
            parsedValue !== undefined && !Number.isNaN(parsedValue)
              ? parsedValue
              : undefined,
          proposed_currency:
            parsedValue !== undefined ? proposedCurrency : undefined,
          proposed_expiry_date: proposedExpiry || undefined,
          proposed_notice_period_days:
            parsedNotice !== undefined && !Number.isNaN(parsedNotice)
              ? parsedNotice
              : undefined,
        },
        renewalCase.version,
      );
      onSuccess();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to resubmit renewal.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <ModalShell title="Resubmit renewal for review" onClose={onClose} widthClass="max-w-lg">
      <form onSubmit={(e) => void handleSubmit(e)} className="flex flex-col gap-4 p-5 text-sm">
        {returnedReviews.length > 0 && (
          <div className="rounded-sm border border-(--color-border) bg-(--color-surface-subtle) p-3 text-xs">
            <div className="font-semibold text-(--color-foreground)">
              Return reason{returnedReviews.length > 1 ? "s" : ""}
            </div>
            <ul className="mt-1 list-disc space-y-0.5 pl-4 text-(--color-destructive)">
              {returnedReviews.map((r) => (
                <li key={r.id}>
                  {r.reviewer_role}: {r.decision_reason}
                </li>
              ))}
            </ul>
          </div>
        )}

        {!newVersionUploaded && (
          <div
            role="status"
            className="flex items-start gap-2 rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) p-3 text-xs text-(--color-warning-fg)"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>
              No new document version has been uploaded since this review was returned. You can
              still resubmit with a response note and/or updated amendment terms below.
            </span>
          </div>
        )}

        <div>
          <label htmlFor="resubmit-note" className="block text-xs font-semibold">
            Response note (required)
          </label>
          <textarea
            id="resubmit-note"
            rows={3}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="e.g., Adjusted annual pricing uplift to 3% within Finance budget and uploaded v2."
            className={INPUT_CLASS}
          />
        </div>

        <fieldset className="rounded-sm border border-(--color-border) p-3">
          <legend className="px-1 text-xs font-semibold text-(--color-muted-foreground)">
            Proposed amendment terms (optional)
          </legend>
          <div className="mt-1 grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="resubmit-value" className="block text-xs font-semibold">
                Proposed value
              </label>
              <input
                id="resubmit-value"
                type="number"
                min={0}
                step="0.01"
                value={proposedValue}
                onChange={(e) => setProposedValue(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label htmlFor="resubmit-currency" className="block text-xs font-semibold">
                Currency
              </label>
              <select
                id="resubmit-currency"
                value={proposedCurrency}
                onChange={(e) => setProposedCurrency(e.target.value)}
                className={INPUT_CLASS}
              >
                {CURRENCY_SELECT_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="resubmit-expiry" className="block text-xs font-semibold">
                Proposed new expiry
              </label>
              <input
                id="resubmit-expiry"
                type="date"
                value={proposedExpiry}
                onChange={(e) => setProposedExpiry(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label htmlFor="resubmit-notice" className="block text-xs font-semibold">
                Notice period (days)
              </label>
              <input
                id="resubmit-notice"
                type="number"
                min={0}
                value={proposedNoticeDays}
                onChange={(e) => setProposedNoticeDays(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>
          </div>
        </fieldset>

        <FieldError id="resubmit-error" message={error} />
        <div className="flex justify-end gap-2 border-t border-(--color-border) pt-3">
          <button type="button" onClick={onClose} className={SECONDARY_BTN}>
            Cancel
          </button>
          <button type="submit" disabled={submitting} className={PRIMARY_BTN}>
            {submitting ? "Resubmitting..." : "Resubmit for review"}
          </button>
        </div>
      </form>
    </ModalShell>
  );
}

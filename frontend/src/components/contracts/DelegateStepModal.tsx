import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, UserCheck } from "lucide-react";
import { useMemo, useRef, useState, type FormEvent } from "react";
import {
  delegateReviewStep,
  fetchUserLookup,
  withRequestConcurrency,
  type ContractDetail,
  type ReviewCycle,
  type ReviewStep,
} from "../../api";
import { useStableIdempotencyKey } from "../../utils/concurrency";
import { formatApiError, formatUserRole } from "../../utils/format";
import { ModalShell } from "../common/ModalShell";

interface DelegateStepModalProps {
  contract: ContractDetail;
  cycle: ReviewCycle;
  step: ReviewStep;
  onClose: () => void;
  onDelegated: (updated: ReviewCycle) => void;
}

export function DelegateStepModal({
  contract,
  cycle,
  step,
  onClose,
  onDelegated,
}: DelegateStepModalProps) {
  const usersQuery = useQuery({ queryKey: ["users"], queryFn: () => fetchUserLookup() });
  const assignedIds = useMemo(
    () => new Set(cycle.steps.map((s) => s.reviewer_user_id)),
    [cycle.steps],
  );
  const eligibleDelegatees = useMemo(
    () =>
      (usersQuery.data ?? []).filter(
        (u) =>
          u.role === step.role &&
          u.id !== contract.owner.id &&
          !assignedIds.has(u.id),
      ),
    [usersQuery.data, step.role, contract.owner.id, assignedIds],
  );

  const [delegateeId, setDelegateeId] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const submittingRef = useRef(false);
  const idempotency = useStableIdempotencyKey();

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (submittingRef.current) return;
    if (!delegateeId) {
      setError("Select a colleague with the same role.");
      return;
    }
    if (reason.trim().length < 3) {
      setError("Provide a short reason for delegation (at least 3 characters).");
      return;
    }
    submittingRef.current = true;
    setSubmitting(true);
    setError(null);
    try {
      const payload = { delegatee_user_id: delegateeId, reason: reason.trim() };
      const key = idempotency.getKeyFor({ cycleId: cycle.id, stepId: step.id, ...payload });
      const updated = await withRequestConcurrency(
        { idempotencyKey: key, ifMatch: cycle.version },
        () => delegateReviewStep(cycle.id, step.id, payload, cycle.version),
      );
      idempotency.clearKey();
      onDelegated(updated);
    } catch (err: unknown) {
      setError(formatApiError(err, "Unable to delegate review step."));
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  }

  return (
    <ModalShell
      title={`Delegate ${formatUserRole(step.role)} review · ${contract.contract_ref}`}
      onClose={onClose}
      widthClass="max-w-lg"
    >
      <form onSubmit={handleSubmit} className="space-y-4 p-5">
        <div className="flex items-start gap-2 rounded-sm border border-(--color-info-border) bg-(--color-info-bg) px-3.5 py-2.5 text-xs text-(--color-foreground)">
          <UserCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-(--color-accent)" aria-hidden="true" />
          <span>
            Delegating transfers <strong>Step {step.sequence}</strong> from{" "}
            <strong>{step.reviewer.full_name}</strong> to another{" "}
            <strong>{formatUserRole(step.role)}</strong> colleague and records an immutable audit event.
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
            htmlFor="delegatee-select"
            className="block text-xs font-semibold text-(--color-foreground)"
          >
            Delegate to ({formatUserRole(step.role)})
          </label>
          <select
            id="delegatee-select"
            value={delegateeId}
            onChange={(e) => setDelegateeId(e.target.value)}
            className="mt-1 h-9.5 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-3 text-sm text-(--color-foreground)"
          >
            <option value="">Select colleague...</option>
            {eligibleDelegatees.map((u) => (
              <option key={u.id} value={u.id}>
                {u.department ? `${u.full_name} (${u.department})` : u.full_name}
              </option>
            ))}
          </select>
          {eligibleDelegatees.length === 0 && !usersQuery.isLoading && (
            <p className="mt-1 text-xs text-(--color-muted-foreground)">
              No eligible unassigned {formatUserRole(step.role)} users available.
            </p>
          )}
        </div>

        <div>
          <label
            htmlFor="delegate-reason"
            className="block text-xs font-semibold text-(--color-foreground)"
          >
            Reason for delegation *
          </label>
          <textarea
            id="delegate-reason"
            rows={2}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="e.g. On annual leave; reassigning to backup Legal counsel"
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
            disabled={submitting || eligibleDelegatees.length === 0}
            className="h-9 cursor-pointer rounded-sm bg-(--color-primary) px-4 text-xs font-semibold text-(--color-on-primary) hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {submitting ? "Delegating..." : "Delegate step"}
          </button>
        </div>
      </form>
    </ModalShell>
  );
}

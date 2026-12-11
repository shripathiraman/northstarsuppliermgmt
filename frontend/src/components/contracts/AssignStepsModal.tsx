import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Plus, ShieldAlert, Trash2 } from "lucide-react";
import { useMemo, useRef, useState, type FormEvent } from "react";
import {
  assignReviewSteps,
  fetchUserLookup,
  withRequestConcurrency,
  type ApproverRole,
  type ContractDetail,
  type ReadinessResponse,
  type ReviewCycle,
} from "../../api";
import { isStaleVersionError, useStableIdempotencyKey } from "../../utils/concurrency";
import { formatApiError, formatDate, formatUserRole } from "../../utils/format";
import { ModalShell } from "../common/ModalShell";

interface StepRowDraft {
  key: string;
  role: ApproverRole;
  reviewer_user_id: string;
  due_date: string;
}

interface AssignStepsModalProps {
  contract: ContractDetail;
  cycle: ReviewCycle;
  readiness?: ReadinessResponse;
  onClose: () => void;
  onSaved: (updated: ReviewCycle) => void;
  onReload: () => void;
}

const ALL_ROLES: ApproverRole[] = ["LEGAL", "FINANCE", "SECURITY", "PROCUREMENT"];

export function AssignStepsModal({
  contract,
  cycle,
  readiness,
  onClose,
  onSaved,
  onReload,
}: AssignStepsModalProps) {
  const usersQuery = useQuery({ queryKey: ["users"], queryFn: () => fetchUserLookup() });
  const suggestedDueDate = readiness?.suggested_due_date ?? "";
  const requiredRoles = readiness?.required_roles ?? ["LEGAL"];

  const [rows, setRows] = useState<StepRowDraft[]>(() => {
    if (cycle.steps.length > 0) {
      return [...cycle.steps]
        .sort((a, b) => a.sequence - b.sequence)
        .map((s) => ({
          key: s.id,
          role: s.role,
          reviewer_user_id: s.reviewer_user_id,
          due_date: s.due_date ?? suggestedDueDate,
        }));
    }
    return requiredRoles.map((role, idx) => ({
      key: `req-${role}-${idx}`,
      role,
      reviewer_user_id: "",
      due_date: suggestedDueDate,
    }));
  });

  const [error, setError] = useState<string | null>(null);
  const [isStale, setIsStale] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const submittingRef = useRef(false);
  const idempotency = useStableIdempotencyKey();

  const users = useMemo(() => usersQuery.data ?? [], [usersQuery.data]);
  const todayIso = new Date().toISOString().slice(0, 10);

  function addRow() {
    setRows((prev) => [
      ...prev,
      {
        key: `step-${Date.now()}-${prev.length}`,
        role: "LEGAL",
        reviewer_user_id: "",
        due_date: suggestedDueDate,
      },
    ]);
    setError(null);
  }

  function removeRow(key: string) {
    setRows((prev) => prev.filter((r) => r.key !== key));
    setError(null);
  }

  function updateRow(key: string, patch: Partial<StepRowDraft>) {
    setRows((prev) =>
      prev.map((r) => (r.key === key ? { ...r, ...patch } : r)),
    );
    setError(null);
  }

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (submittingRef.current) return;
    if (rows.length === 0) {
      setError("Assign at least one reviewer step.");
      return;
    }
    const missing = rows.find((r) => !r.reviewer_user_id);
    if (missing) {
      setError(`Select a user for the ${formatUserRole(missing.role)} step.`);
      return;
    }
    submittingRef.current = true;
    setSubmitting(true);
    setError(null);
    setIsStale(false);
    try {
      const payload = rows.map((r, idx) => ({
        reviewer_user_id: r.reviewer_user_id,
        role: r.role,
        sequence: idx + 1,
        due_date: r.due_date || null,
      }));
      const key = idempotency.getKeyFor({ cycleId: cycle.id, version: cycle.version, payload });
      const updated = await withRequestConcurrency(
        { idempotencyKey: key, ifMatch: cycle.version },
        () => assignReviewSteps(cycle.id, payload, cycle.version),
      );
      idempotency.clearKey();
      onSaved(updated);
    } catch (err: unknown) {
      if (isStaleVersionError(err)) {
        setIsStale(true);
        setError("This review cycle was modified by someone else. Reload before saving.");
      } else {
        setError(formatApiError(err, "Unable to save reviewers."));
      }
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  }

  return (
    <ModalShell
      title={`Assign reviewers · ${contract.contract_ref}`}
      onClose={onClose}
      widthClass="max-w-2xl"
    >
      <form onSubmit={handleSubmit} className="space-y-4 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-sm border border-(--color-info-border) bg-(--color-info-bg) px-3.5 py-2.5 text-xs text-(--color-foreground)">
          <div>
            <span className="font-semibold">Required roles for this cycle: </span>
            {requiredRoles.map(formatUserRole).join(", ")}
          </div>
          {suggestedDueDate && (
            <span className="text-(--color-muted-foreground)">
              Suggested due date: <strong>{formatDate(suggestedDueDate)}</strong>
            </span>
          )}
        </div>

        <div className="flex items-start gap-2 rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) px-3.5 py-2 text-xs text-(--color-warning-fg)">
          <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>
            Steps run sequentially (Step 1 → Step 2 → …). Contract owner{" "}
            <strong>{contract.owner.full_name}</strong> cannot be assigned as a reviewer.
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

        <div className="space-y-2.5">
          {rows.map((row, idx) => {
            const takenElsewhere = new Set(
              rows.filter((o) => o.key !== row.key).map((o) => o.reviewer_user_id).filter(Boolean),
            );
            const eligible = users.filter(
              (u) =>
                u.id !== contract.owner.id &&
                !takenElsewhere.has(u.id) &&
                u.role === row.role,
            );
            return (
              <div
                key={row.key}
                className="grid items-end gap-2 rounded-sm border border-(--color-border) bg-(--color-surface-subtle) p-3 sm:grid-cols-[52px_130px_1fr_145px_36px]"
              >
                <div className="pb-2 text-xs font-semibold text-(--color-muted-foreground)">
                  Step {idx + 1}
                </div>
                <div>
                  <label
                    htmlFor={`step-role-${row.key}`}
                    className="block text-[11px] font-semibold text-(--color-muted-foreground)"
                  >
                    Role
                  </label>
                  <select
                    id={`step-role-${row.key}`}
                    value={row.role}
                    onChange={(e) => {
                      const nextRole = e.target.value as ApproverRole;
                      updateRow(row.key, { role: nextRole, reviewer_user_id: "" });
                    }}
                    className="mt-1 h-9 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-2 text-xs text-(--color-foreground)"
                  >
                    {ALL_ROLES.map((role) => (
                      <option key={role} value={role}>
                        {formatUserRole(role)}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label
                    htmlFor={`step-user-${row.key}`}
                    className="block text-[11px] font-semibold text-(--color-muted-foreground)"
                  >
                    Reviewer
                  </label>
                  <select
                    id={`step-user-${row.key}`}
                    value={row.reviewer_user_id}
                    onChange={(e) => updateRow(row.key, { reviewer_user_id: e.target.value })}
                    className="mt-1 h-9 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-2 text-xs text-(--color-foreground)"
                  >
                    <option value="">Select reviewer...</option>
                    {eligible.map((u) => (
                      <option key={u.id} value={u.id}>
                        {u.full_name}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label
                    htmlFor={`step-due-${row.key}`}
                    className="block text-[11px] font-semibold text-(--color-muted-foreground)"
                  >
                    Due date
                  </label>
                  <input
                    id={`step-due-${row.key}`}
                    type="date"
                    min={row.due_date && row.due_date < todayIso ? row.due_date : todayIso}
                    value={row.due_date}
                    onChange={(e) => updateRow(row.key, { due_date: e.target.value })}
                    className="mt-1 h-9 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-2 text-xs text-(--color-foreground)"
                  />
                </div>

                <button
                  type="button"
                  onClick={() => removeRow(row.key)}
                  disabled={rows.length <= 1}
                  aria-label={`Remove step ${idx + 1}`}
                  className="inline-flex h-9 w-9 cursor-pointer items-center justify-center rounded-sm border border-(--color-border) bg-(--color-card) text-(--color-muted-foreground) hover:bg-(--color-danger-bg) hover:text-(--color-danger-fg) disabled:cursor-not-allowed disabled:opacity-40"
                >
                  <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            );
          })}

          <button
            type="button"
            onClick={addRow}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-sm border border-(--color-border) bg-(--color-card) px-3 py-1.5 text-xs font-semibold text-(--color-foreground) hover:bg-(--color-surface-subtle)"
          >
            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
            Add step
          </button>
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
            {submitting ? "Saving..." : "Save reviewers"}
          </button>
        </div>
      </form>
    </ModalShell>
  );
}


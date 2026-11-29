import { AlertTriangle, Lock, Trash2, UserPlus } from "lucide-react";
import type { FormEvent } from "react";
import type {
  ApproverRole,
  AssignableApprovalStatus,
  ContractDetail,
  UserSummary,
} from "../../../api";
import { formatUserRole } from "../../../utils/format";
import {
  SearchableSelect,
  type SearchableSelectOption,
} from "../../common/SearchableSelect";
import {
  APPROVER_ROLE_OPTIONS,
  APPROVER_STATUS_OPTIONS,
  type ApproverRowDraft,
} from "./types";

interface Step3ApproversReviewProps {
  createdContract: ContractDetail;
  step3Error: string | null;
  approvers: ApproverRowDraft[];
  allUsers: UserSummary[];
  step3Submitting: boolean;
  updateApproverRow: (key: string, patch: Partial<ApproverRowDraft>) => void;
  removeApproverRow: (key: string) => void;
  addApproverRow: () => void;
  onSubmit: (e: FormEvent<HTMLFormElement>) => void;
  onFinishWithoutApprovers: () => void;
  /** Overrides for reuse outside the wizard (e.g. Manage approvers). */
  submitLabel?: string;
  /** Shows a Back button that returns to the previous wizard step. */
  onBack?: () => void;
  secondaryLabel?: string;
  /** Rows whose decision is recorded (DONE/RETURNED): shown read-only, cannot be removed. */
  lockedRows?: ReadonlyMap<string, { userName: string; statusLabel: string }>;
}

export function Step3ApproversReview({
  createdContract,
  step3Error,
  approvers,
  allUsers,
  step3Submitting,
  updateApproverRow,
  removeApproverRow,
  addApproverRow,
  onSubmit,
  onFinishWithoutApprovers,
  onBack,
  submitLabel = "Save Approvers & Open in Workspace",
  secondaryLabel = "Finish without approvers",
  lockedRows,
}: Step3ApproversReviewProps) {
  return (
    <form onSubmit={onSubmit} className="space-y-5 p-6">
      <div className="flex items-start gap-2.5 rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) px-4 py-3 text-xs text-(--color-warning-fg)">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
        <div>
          Contract owner is <strong>{createdContract.owner.full_name}</strong>.
          Per <strong>BR-11 (No self-approval)</strong>, the owner is excluded
          from approver selection.
        </div>
      </div>

      {step3Error && (
        <div
          role="alert"
          className="rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-4 py-2.5 text-xs font-medium text-(--color-danger-fg)"
        >
          {step3Error}
        </div>
      )}

      <div className="space-y-3">
        {approvers.map((row, idx) => {
          const takenByOtherRows = new Set(
            approvers
              .filter((other) => other.key !== row.key)
              .map((other) => other.approver_user_id)
              .filter(Boolean),
          );
          const eligibleUsers = allUsers.filter(
            (u) =>
              u.id !== createdContract.owner.id &&
              !takenByOtherRows.has(u.id) &&
              u.role === row.approver_role,
          );
          const todayIso = new Date().toISOString().slice(0, 10);

          const eligibleUserOptions: SearchableSelectOption[] =
            eligibleUsers.map((u) => ({
              value: u.id,
              label: `${u.full_name} (${formatUserRole(u.role)})`,
              searchText: `${u.full_name} ${u.role} ${formatUserRole(u.role)}`,
            }));

          const locked = lockedRows?.get(row.key);
          if (locked) {
            const roleLabel =
              APPROVER_ROLE_OPTIONS.find((o) => o.value === row.approver_role)?.label ??
              row.approver_role;
            return (
              <div
                key={row.key}
                data-testid={`locked-approver-${row.key}`}
                className="flex flex-wrap items-center gap-3 rounded-sm border border-(--color-border) bg-(--color-muted) p-3.5 text-xs text-(--color-foreground)"
              >
                <span className="font-bold text-(--color-muted-foreground)">Step #{idx + 1}</span>
                <span className="font-semibold">{roleLabel}</span>
                <span>{locked.userName}</span>
                <span className="rounded-sm border border-(--color-border) bg-(--color-card) px-2 py-0.5 font-semibold">
                  {locked.statusLabel}
                </span>
                <span className="ml-auto inline-flex items-center gap-1 text-(--color-muted-foreground)">
                  <Lock className="h-3.5 w-3.5" aria-hidden="true" />
                  Decision recorded – cannot be removed
                </span>
              </div>
            );
          }

          return (
            <div
              key={row.key}
              className="grid grid-cols-1 items-end gap-3 rounded-sm border border-(--color-border) bg-(--color-surface-subtle) p-3.5 sm:grid-cols-[90px_140px_1fr_130px_140px_36px]"
            >
              <div className="text-xs font-bold text-(--color-muted-foreground)">
                Step #{idx + 1}
              </div>

              <div>
                <label
                  htmlFor={`approver-role-${row.key}`}
                  className="block text-[11px] font-semibold text-(--color-muted-foreground)"
                >
                  Role
                </label>
                <SearchableSelect
                  id={`approver-role-${row.key}`}
                  value={row.approver_role}
                  options={APPROVER_ROLE_OPTIONS}
                  onChange={(val) => {
                    if (val) {
                      const currentUser = allUsers.find(
                        (u) => u.id === row.approver_user_id,
                      );
                      updateApproverRow(row.key, {
                        approver_role: val as ApproverRole,
                        approver_user_id:
                          currentUser && currentUser.role === val
                            ? row.approver_user_id
                            : "",
                      });
                    }
                  }}
                  placeholder="Select role..."
                  listboxLabel={`Approver ${idx + 1} roles`}
                  emptyMessage="No matching roles found."
                  compact
                />
              </div>

              <div>
                <label
                  htmlFor={`approver-user-${row.key}`}
                  className="block text-[11px] font-semibold text-(--color-muted-foreground)"
                >
                  Approver
                </label>
                <SearchableSelect
                  id={`approver-user-${row.key}`}
                  value={row.approver_user_id}
                  options={eligibleUserOptions}
                  onChange={(val) =>
                    updateApproverRow(row.key, {
                      approver_user_id: val,
                    })
                  }
                  placeholder="Select user..."
                  listboxLabel={`Approver ${idx + 1} users`}
                  emptyMessage="No matching users found."
                  allowEmpty
                  compact
                />
              </div>

              <div>
                <label
                  htmlFor={`approver-status-${row.key}`}
                  className="block text-[11px] font-semibold text-(--color-muted-foreground)"
                >
                  Status
                </label>
                <SearchableSelect
                  id={`approver-status-${row.key}`}
                  value={row.status}
                  options={APPROVER_STATUS_OPTIONS}
                  onChange={(val) => {
                    if (val) {
                      updateApproverRow(row.key, {
                        status: val as AssignableApprovalStatus,
                      });
                    }
                  }}
                  placeholder="Select status..."
                  listboxLabel={`Approver ${idx + 1} statuses`}
                  emptyMessage="No matching statuses found."
                  compact
                />
              </div>

              <div>
                <label
                  htmlFor={`approver-due-${row.key}`}
                  className="block text-[11px] font-semibold text-(--color-muted-foreground)"
                >
                  Due date
                </label>
                <input
                  id={`approver-due-${row.key}`}
                  type="date"
                  min={todayIso}
                  value={row.due_date}
                  onChange={(e) =>
                    updateApproverRow(row.key, {
                      due_date: e.target.value,
                    })
                  }
                  className="mt-1 h-9 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-2 text-xs text-(--color-foreground)"
                />
              </div>

              <button
                type="button"
                onClick={() => removeApproverRow(row.key)}
                aria-label={`Remove approver row ${idx + 1}`}
                className="inline-flex h-9 w-9 cursor-pointer items-center justify-center rounded-sm border border-(--color-border) bg-(--color-card) text-(--color-muted-foreground) hover:bg-(--color-danger-bg) hover:text-(--color-danger-fg)"
              >
                <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </div>
          );
        })}

        <button
          type="button"
          onClick={addApproverRow}
          className="inline-flex cursor-pointer items-center gap-1.5 rounded-sm border border-(--color-border) bg-(--color-card) px-3.5 py-2 text-xs font-semibold text-(--color-foreground) hover:bg-(--color-surface-subtle)"
        >
          <UserPlus className="h-3.5 w-3.5" aria-hidden="true" />
          Add approver
        </button>
      </div>

      <div className="flex justify-between gap-3 border-t border-(--color-border) pt-4">
        <div className="flex gap-3">
          {onBack && (
            <button
              type="button"
              onClick={onBack}
              className="h-9.5 cursor-pointer rounded-sm border border-(--color-border) bg-(--color-card) px-4 text-xs font-semibold text-(--color-foreground) hover:bg-(--color-surface-subtle)"
            >
              Back
            </button>
          )}
        <button
          type="button"
          onClick={onFinishWithoutApprovers}
          className="h-9.5 cursor-pointer rounded-sm border border-(--color-border) bg-(--color-card) px-4 text-xs font-semibold text-(--color-muted-foreground) hover:bg-(--color-surface-subtle) hover:text-(--color-foreground)"
        >
          {secondaryLabel}
        </button>
        </div>
        <button
          type="submit"
          disabled={step3Submitting}
          className="h-9.5 cursor-pointer rounded-sm bg-(--color-primary) px-5 text-xs font-semibold text-(--color-on-primary) transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {step3Submitting ? "Saving approvers..." : submitLabel}
        </button>
      </div>
    </form>
  );
}

import { Users } from "lucide-react";
import type { Approval, ApprovalStatus } from "../../api";
import { formatApprovalStatus, formatApproverRole, formatDate } from "../../utils/format";

interface ApprovalsPanelProps {
  approvals: Approval[] | undefined;
  isLoading: boolean;
  /** Shown only when provided (Procurement / Admin, contract not SIGNED / ACTIVE / TERMINATED). */
  onManage?: () => void;
}

function statusPillClass(status: ApprovalStatus): string {
  switch (status) {
    case "DONE":
      return "border border-(--color-success-border) bg-(--color-success-bg) text-(--color-success-fg)";
    case "IN_REVIEW":
      return "border border-(--color-info-border) bg-(--color-info-bg) text-(--color-info-fg)";
    case "RETURNED":
      return "border border-(--color-danger-border) bg-(--color-danger-bg) text-(--color-danger-fg)";
    case "PENDING":
    default:
      return "border border-(--color-warning-border) bg-(--color-warning-bg) text-(--color-warning-fg)";
  }
}

export function ApprovalsPanel({ approvals, isLoading, onManage }: ApprovalsPanelProps) {
  return (
    <section
      aria-label="Approvals"
      className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-md border border-(--color-border) bg-(--color-card)"
    >
      <div className="flex shrink-0 items-center justify-between border-b border-(--color-border) px-4 py-3">
        <span className="text-[11px] font-bold tracking-widest text-(--color-muted-foreground) uppercase">
          Approvals
        </span>
        {onManage && (
          <button
            type="button"
            onClick={onManage}
            className="inline-flex cursor-pointer items-center gap-1 rounded-sm text-xs font-semibold text-(--color-accent) hover:underline focus-visible:outline-2 focus-visible:outline-(--color-ring)"
          >
            <Users className="h-3.5 w-3.5" aria-hidden="true" />
            Manage approvers
          </button>
        )}
      </div>
      <div className="flex-1 overflow-y-auto">
        {isLoading ? (
          <div className="space-y-2 p-4">
            <div className="h-8 animate-pulse rounded-sm bg-(--color-muted)" />
            <div className="h-8 animate-pulse rounded-sm bg-(--color-muted)" />
          </div>
        ) : !approvals || approvals.length === 0 ? (
          <p className="px-4 py-4 text-xs text-(--color-muted-foreground)">No approvers assigned</p>
        ) : (
          <ul className="divide-y divide-(--color-border)">
            {approvals.map((item) => (
              <li
                key={item.id}
                className="flex items-center gap-2.5 px-4 py-2.5 text-xs"
              >
                <div className="w-24 shrink-0 font-semibold text-(--color-foreground)">
                  {formatApproverRole(item.approver_role)}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="truncate text-(--color-muted-foreground)">
                    {item.approver.full_name}
                  </div>
                  {item.due_date && (
                    <div className="text-[11px] text-(--color-muted-foreground)">
                      Due {formatDate(item.due_date)}
                    </div>
                  )}
                </div>
                <span
                  className={`shrink-0 rounded-sm px-2 py-0.5 text-[11px] font-semibold ${statusPillClass(
                    item.status,
                  )}`}
                >
                  {formatApprovalStatus(item.status)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}

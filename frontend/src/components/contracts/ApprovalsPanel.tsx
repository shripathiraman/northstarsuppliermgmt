import type { Approval, ApprovalStatus } from "../../api";
import { formatApprovalStatus, formatApproverRole, formatDate } from "../../utils/format";

interface ApprovalsPanelProps {
  approvals: Approval[] | undefined;
  isLoading: boolean;
}

function statusPillClass(status: ApprovalStatus): string {
  switch (status) {
    case "DONE":
      return "border border-[var(--color-success-border)] bg-[var(--color-success-bg)] text-[var(--color-success-fg)]";
    case "IN_REVIEW":
      return "border border-[var(--color-info-border)] bg-[var(--color-info-bg)] text-[var(--color-info-fg)]";
    case "RETURNED":
      return "border border-[var(--color-danger-border)] bg-[var(--color-danger-bg)] text-[var(--color-danger-fg)]";
    case "PENDING":
    default:
      return "border border-[var(--color-warning-border)] bg-[var(--color-warning-bg)] text-[var(--color-warning-fg)]";
  }
}

export function ApprovalsPanel({ approvals, isLoading }: ApprovalsPanelProps) {
  return (
    <section
      aria-label="Approvals"
      className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-[var(--radius-md)] border border-[var(--color-border)] bg-[var(--color-card)]"
    >
      <div className="shrink-0 border-b border-[var(--color-border)] px-4 py-3 text-[11px] font-bold tracking-widest text-[var(--color-muted-foreground)] uppercase">
        Approvals
      </div>
      <div className="flex-1 overflow-y-auto">
        {isLoading ? (
          <div className="space-y-2 p-4">
            <div className="h-8 animate-pulse rounded-[var(--radius-sm)] bg-[var(--color-muted)]" />
            <div className="h-8 animate-pulse rounded-[var(--radius-sm)] bg-[var(--color-muted)]" />
          </div>
        ) : !approvals || approvals.length === 0 ? (
          <p className="px-4 py-4 text-xs text-[var(--color-muted-foreground)]">No approvers assigned</p>
        ) : (
          <ul className="divide-y divide-[var(--color-border)]">
            {approvals.map((item) => (
              <li
                key={item.id}
                className="flex items-center gap-2.5 px-4 py-2.5 text-xs"
              >
                <div className="w-24 shrink-0 font-semibold text-[var(--color-foreground)]">
                  {formatApproverRole(item.approver_role)}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="truncate text-[var(--color-muted-foreground)]">
                    {item.approver.full_name}
                  </div>
                  {item.due_date && (
                    <div className="text-[11px] text-[var(--color-muted-foreground)]">
                      Due {formatDate(item.due_date)}
                    </div>
                  )}
                </div>
                <span
                  className={`shrink-0 rounded-[var(--radius-sm)] px-2 py-0.5 text-[11px] font-semibold ${statusPillClass(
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

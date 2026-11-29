import type { Approval, ApprovalStatus } from "../../api";
import { formatApprovalStatus, formatApproverRole, formatDate } from "../../utils/format";

interface ApprovalsPanelProps {
  approvals: Approval[] | undefined;
  isLoading: boolean;
}

function statusPillClass(status: ApprovalStatus): string {
  switch (status) {
    case "DONE":
      return "bg-[#e6f4ee] text-[#0b6e4f]";
    case "IN_REVIEW":
      return "bg-[#e8efff] text-[#1d4ed8]";
    case "RETURNED":
      return "bg-[#fdecea] text-[#b42318]";
    case "PENDING":
    default:
      return "bg-[#fef0e0] text-[#b54708]";
  }
}

export function ApprovalsPanel({ approvals, isLoading }: ApprovalsPanelProps) {
  return (
    <section
      aria-label="Approvals"
      className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-xl border border-[#e4e7ec] bg-white"
    >
      <div className="shrink-0 border-b border-[#e4e7ec] px-4 py-3 text-[11px] font-bold tracking-wider text-[#667085]">
        APPROVALS
      </div>
      <div className="flex-1 overflow-y-auto">
        {isLoading ? (
          <div className="space-y-2 p-4">
            <div className="h-8 animate-pulse rounded bg-slate-100" />
            <div className="h-8 animate-pulse rounded bg-slate-100" />
          </div>
        ) : !approvals || approvals.length === 0 ? (
          <p className="px-4 py-4 text-xs text-[#667085]">No approvers assigned</p>
        ) : (
          <ul className="divide-y divide-[#e4e7ec]">
            {approvals.map((item) => (
              <li
                key={item.id}
                className="flex items-center gap-2.5 px-4 py-2.5 text-xs"
              >
                <div className="w-24 shrink-0 font-semibold text-[#1c2333]">
                  {formatApproverRole(item.approver_role)}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="truncate text-[#475467]">
                    {item.approver.full_name}
                  </div>
                  {item.due_date && (
                    <div className="text-[11px] text-[#667085]">
                      Due {formatDate(item.due_date)}
                    </div>
                  )}
                </div>
                <span
                  className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-semibold ${statusPillClass(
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

import { ArrowRight } from "lucide-react";
import type { NeedsActionItem, NeedsActionReason } from "../../api";
import { formatDate } from "../../utils/format";

const REASON_CHIP: Record<NeedsActionReason, { label: string; className: string }> = {
  AT_RISK: {
    label: "At risk",
    className:
      "border-(--color-danger-border) bg-(--color-danger-bg) text-(--color-danger-fg)",
  },
  AWAITING_ME: {
    label: "Awaiting me",
    className: "border-(--color-accent) bg-(--color-accent-subtle) text-(--color-accent-text)",
  },
  DUE_SOON: {
    label: "Due soon",
    className:
      "border-(--color-warning-border) bg-(--color-warning-bg) text-(--color-warning-fg)",
  },
};

export function formatDaysLeft(days: number): string {
  if (days < 0) return `Passed ${Math.abs(days)} ${Math.abs(days) === 1 ? "day" : "days"} ago`;
  if (days === 0) return "Today";
  return `${days} ${days === 1 ? "day" : "days"}`;
}

interface NeedsActionTableProps {
  items: NeedsActionItem[];
  total: number;
  onOpenContract: (contractId: string) => void;
  onViewAll: () => void;
}

/** Mobile label shown before each cell value when rows stack below 768 px. */
function CellLabel({ children }: { children: string }) {
  return (
    <span className="mr-2 text-xs font-semibold text-(--color-muted-foreground) md:hidden">
      {children}
    </span>
  );
}

const TD = "block px-4 py-1 md:table-cell md:py-2.5 md:align-top";
const TH = "px-4 py-2 text-left text-xs font-semibold text-(--color-muted-foreground)";

/** CC-12 Needs action: top visible contracts by urgency; each row opens the contract page. */
export function NeedsActionTable({ items, total, onOpenContract, onViewAll }: NeedsActionTableProps) {
  return (
    <section
      aria-labelledby="needs-action-heading"
      className="rounded-md border border-(--color-border) bg-(--color-card)"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-(--color-border) px-4 py-3">
        <h2 id="needs-action-heading" className="text-sm font-bold text-(--color-foreground)">
          Needs action{" "}
          <span className="font-medium text-(--color-muted-foreground) tabular-nums">
            ({items.length < total ? `${items.length} of ${total}` : total})
          </span>
        </h2>
        <button
          type="button"
          onClick={onViewAll}
          className="inline-flex cursor-pointer items-center gap-1 rounded-sm px-2 py-1 text-xs font-semibold text-(--color-accent-text) hover:bg-(--color-surface-subtle) hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
        >
          View all
          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
        </button>
      </div>

      {items.length === 0 ? (
        <p className="px-4 py-6 text-sm text-(--color-muted-foreground)">
          Nothing needs action right now.
        </p>
      ) : (
        <table className="block w-full text-sm md:table">
          <thead className="hidden md:table-header-group">
            <tr className="border-b border-(--color-border)">
              <th scope="col" className={TH}>Contract</th>
              <th scope="col" className={TH}>Supplier</th>
              <th scope="col" className={TH}>Owner</th>
              <th scope="col" className={TH}>Notice deadline</th>
              <th scope="col" className={`${TH} text-right`}>Days left</th>
              <th scope="col" className={TH}>Reason</th>
            </tr>
          </thead>
          <tbody className="block md:table-row-group">
            {items.map((item) => {
              const chip = REASON_CHIP[item.reason];
              return (
                <tr
                  key={item.contract_id}
                  onClick={() => onOpenContract(item.contract_id)}
                  className="block cursor-pointer border-b border-(--color-border) py-2 transition-colors duration-150 last:border-b-0 hover:bg-(--color-surface-subtle) motion-reduce:transition-none md:table-row md:py-0"
                >
                  <td className={TD}>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onOpenContract(item.contract_id);
                      }}
                      className="cursor-pointer rounded-sm text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
                    >
                      <span className="block font-mono text-xs font-semibold text-(--color-accent-text)">
                        {item.contract_ref}
                      </span>
                      <span className="block font-medium text-(--color-foreground)">
                        {item.title}
                      </span>
                    </button>
                  </td>
                  <td className={TD}>
                    <CellLabel>Supplier</CellLabel>
                    {item.supplier_name}
                  </td>
                  <td className={TD}>
                    <CellLabel>Owner</CellLabel>
                    {item.owner_name}
                  </td>
                  <td className={`${TD} whitespace-nowrap`}>
                    <CellLabel>Notice deadline</CellLabel>
                    {formatDate(item.notice_deadline)}
                  </td>
                  <td
                    className={`${TD} whitespace-nowrap tabular-nums md:text-right ${
                      item.days_to_notice < 0
                        ? "font-semibold text-(--color-danger-fg)"
                        : "text-(--color-foreground)"
                    }`}
                  >
                    <CellLabel>Days left</CellLabel>
                    {formatDaysLeft(item.days_to_notice)}
                  </td>
                  <td className={TD}>
                    <span
                      className={`inline-flex items-center rounded-sm border px-2 py-0.5 text-xs font-semibold ${chip.className}`}
                    >
                      {chip.label}
                    </span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </section>
  );
}

import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  Banknote,
  CalendarClock,
  FileCheck2,
  Gauge,
  GitPullRequestArrow,
  UserCheck,
} from "lucide-react";
import {
  getDashboardSummary,
  type BucketFilter,
  type DashboardKpis,
  type LiveValueEntry,
} from "../api";
import type { ContractFilterState } from "../components/contracts/ContractListFilters";
import { KpiCard } from "../components/dashboard/KpiCard";
import { NeedsActionTable } from "../components/dashboard/NeedsActionTable";
import { formatCurrency, formatDate } from "../utils/format";

export interface OpenWorkspaceTarget {
  bucket?: BucketFilter;
  filters?: Partial<ContractFilterState>;
}

interface DashboardPageProps {
  userId: string;
  onOpenWorkspace: (target: OpenWorkspaceTarget) => void;
  onOpenContract: (contractId: string) => void;
}

export const DASHBOARD_SUMMARY_QUERY_KEY = "dashboard-summary";

function formatLiveAmount(entry: LiveValueEntry): string {
  return formatCurrency(Number(entry.amount), entry.currency) ?? `${entry.currency} ${entry.amount}`;
}

function isEmptyPortfolio(kpis: DashboardKpis, needsActionTotal: number): boolean {
  return (
    kpis.live_value.length === 0 &&
    kpis.live_without_value === 0 &&
    kpis.active_contracts === 0 &&
    kpis.notice_90_days === 0 &&
    kpis.at_risk === 0 &&
    kpis.awaiting_me === 0 &&
    kpis.open_review_cycles === 0 &&
    needsActionTotal === 0
  );
}

const GRID = "grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6";

/** CC-12 Portfolio overview: current-state KPIs and Needs action for visible contracts. */
export function DashboardPage({ userId, onOpenWorkspace, onOpenContract }: DashboardPageProps) {
  const query = useQuery({
    queryKey: [DASHBOARD_SUMMARY_QUERY_KEY, userId],
    queryFn: getDashboardSummary,
  });
  const data = query.data;

  return (
    <main
      aria-labelledby="overview-heading"
      className="min-h-0 min-w-0 flex-1 overflow-y-auto p-4 sm:p-6"
    >
      <div className="mx-auto flex max-w-350 flex-col gap-5">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div>
            <h1
              id="overview-heading"
              className="flex items-center gap-2 text-lg font-bold tracking-tight text-(--color-foreground)"
            >
              <Gauge className="h-5 w-5" aria-hidden="true" />
              Portfolio overview
            </h1>
            <p className="text-xs text-(--color-muted-foreground)">
              As of {data ? formatDate(data.as_of) : "–"} · contracts visible to you
            </p>
          </div>
        </div>

        {query.isError && (
          <div
            role="alert"
            className="flex items-center justify-between gap-3 rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-4 py-2 text-sm text-(--color-danger-fg)"
          >
            <span>Overview unavailable – Retry</span>
            <button
              type="button"
              onClick={() => void query.refetch()}
              className="cursor-pointer rounded-sm border border-(--color-danger-border) bg-(--color-card) px-3 py-1 text-xs font-semibold text-(--color-danger-fg) hover:bg-(--color-surface-subtle) focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
            >
              Retry
            </button>
          </div>
        )}

        {query.isPending && !query.isError && (
          <div aria-busy="true" className={GRID}>
            <span className="sr-only">Loading overview…</span>
            {Array.from({ length: 6 }, (_, i) => (
              <div
                key={i}
                aria-hidden="true"
                className="h-28 animate-pulse rounded-md border border-(--color-border) bg-(--color-muted) motion-reduce:animate-none"
              />
            ))}
          </div>
        )}

        {data && (
          <>
            {isEmptyPortfolio(data.kpis, data.needs_action_total) && (
              <p
                role="status"
                className="rounded-md border border-(--color-border) bg-(--color-card) px-4 py-3 text-sm text-(--color-muted-foreground)"
              >
                No contracts visible to you yet
              </p>
            )}

            <section aria-label="Key figures" className={GRID}>
              <KpiCard
                title="Live value"
                description="Signed and active, not expired"
                icon={Banknote}
                onClick={() => onOpenWorkspace({ filters: { status: ["ACTIVE", "SIGNED"] } })}
              >
                {data.kpis.live_value.length === 0 ? (
                  <span className="block text-2xl">–</span>
                ) : (
                  <span className="flex flex-col">
                    {data.kpis.live_value.map((entry) => (
                      <span
                        key={entry.currency}
                        className={data.kpis.live_value.length > 1 ? "text-lg" : "text-2xl"}
                      >
                        {formatLiveAmount(entry)}
                      </span>
                    ))}
                  </span>
                )}
                {data.kpis.live_without_value > 0 && (
                  <span className="block text-xs font-medium text-(--color-muted-foreground)">
                    + {data.kpis.live_without_value} without value
                  </span>
                )}
              </KpiCard>
              <KpiCard
                title="Active contracts"
                description="Active, not expired"
                icon={FileCheck2}
                onClick={() => onOpenWorkspace({ filters: { status: ["ACTIVE"] } })}
              >
                <span className="text-3xl">{data.kpis.active_contracts}</span>
              </KpiCard>
              <KpiCard
                title="Notice ≤ 90 days"
                description="Due soon or at risk, not expired"
                icon={CalendarClock}
                tone="warning"
              >
                <span className="text-3xl">{data.kpis.notice_90_days}</span>
              </KpiCard>
              <KpiCard
                title="At risk"
                description="Notice ≤ 30 days or passed"
                icon={AlertTriangle}
                tone="danger"
                onClick={() => onOpenWorkspace({ bucket: "AT_RISK" })}
              >
                <span className="text-3xl">{data.kpis.at_risk}</span>
              </KpiCard>
              <KpiCard
                title="Awaiting me"
                description="Review steps waiting for you"
                icon={UserCheck}
                tone="accent"
                onClick={() => onOpenWorkspace({ bucket: "AWAITING_ME" })}
              >
                <span className="text-3xl">{data.kpis.awaiting_me}</span>
              </KpiCard>
              <KpiCard
                title="Open review cycles"
                description="Contracts with a cycle open or in review"
                icon={GitPullRequestArrow}
                onClick={() => onOpenWorkspace({ filters: { status: ["IN_REVIEW"] } })}
              >
                <span className="text-3xl">{data.kpis.open_review_cycles}</span>
              </KpiCard>
            </section>

            <NeedsActionTable
              items={data.needs_action}
              total={data.needs_action_total}
              onOpenContract={onOpenContract}
              onViewAll={() =>
                onOpenWorkspace({ filters: { sort: "notice_deadline", order: "asc" } })
              }
            />
          </>
        )}
      </div>
    </main>
  );
}

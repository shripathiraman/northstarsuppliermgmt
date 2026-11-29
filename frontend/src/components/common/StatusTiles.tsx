import { AlertTriangle, ChevronRight, Clock, UserCheck } from "lucide-react";
import type { BucketFilter, WorkspaceSummary } from "../../api";

interface StatusTilesProps {
  summary: WorkspaceSummary | undefined;
  isLoading: boolean;
  isError: boolean;
  activeBucket: BucketFilter | null;
  onToggleBucket: (bucket: BucketFilter) => void;
  onRetry: () => void;
}

interface TileConfig {
  key: BucketFilter;
  title: string;
  description: string;
  countColor: string;
  activeRing: string;
  icon: typeof Clock;
}

const TILES: TileConfig[] = [
  {
    key: "DUE_SOON",
    title: "Due soon",
    description: "Notice deadline in 31–90 days",
    countColor: "text-[var(--color-warning-fg)]",
    activeRing:
      "border-[var(--color-warning-border)] bg-[var(--color-warning-bg)] ring-1 ring-[var(--color-warning-fg)]",
    icon: Clock,
  },
  {
    key: "AWAITING_ME",
    title: "Awaiting me",
    description: "Approvals pending with you",
    countColor: "text-[var(--color-accent-text)]",
    activeRing:
      "border-[var(--color-accent)] bg-[var(--color-accent-subtle)] ring-1 ring-[var(--color-accent)]",
    icon: UserCheck,
  },
  {
    key: "AT_RISK",
    title: "At risk",
    description: "Notice deadline ≤ 30 days or passed",
    countColor: "text-[var(--color-danger-fg)]",
    activeRing:
      "border-[var(--color-danger-border)] bg-[var(--color-danger-bg)] ring-1 ring-[var(--color-danger-fg)]",
    icon: AlertTriangle,
  },
];

export function StatusTiles({
  summary,
  isLoading,
  isError,
  activeBucket,
  onToggleBucket,
  onRetry,
}: StatusTilesProps) {
  const countFor = (key: BucketFilter): string => {
    if (isError || isLoading || !summary) return "–";
    if (key === "DUE_SOON") return String(summary.due_soon);
    if (key === "AWAITING_ME") return String(summary.awaiting_me);
    return String(summary.at_risk);
  };

  return (
    <section
      aria-label="Contract status summary"
      className="px-4 pt-4 sm:px-6 sm:pt-5"
    >
      {isError && (
        <div
          role="alert"
          className="mb-3 flex items-center justify-between rounded-[var(--radius-sm)] border border-[var(--color-danger-border)] bg-[var(--color-danger-bg)] px-4 py-2 text-sm text-[var(--color-danger-fg)]"
        >
          <span>Counts unavailable – Retry</span>
          <button
            type="button"
            onClick={onRetry}
            className="cursor-pointer rounded-[var(--radius-sm)] border border-[var(--color-danger-border)] bg-[var(--color-card)] px-3 py-1 text-xs font-semibold text-[var(--color-danger-fg)] hover:bg-[var(--color-surface-subtle)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--color-ring)]"
          >
            Retry
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {TILES.map((tile) => {
          const isActive = activeBucket === tile.key;
          const Icon = tile.icon;
          return (
            <button
              key={tile.key}
              type="button"
              aria-pressed={isActive}
              onClick={() => onToggleBucket(tile.key)}
              className={`flex cursor-pointer items-center gap-3.5 rounded-[var(--radius-md)] border px-4 py-3.5 text-left transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--color-ring)] ${
                isActive
                  ? tile.activeRing
                  : "border-[var(--color-border)] bg-[var(--color-card)] hover:border-[var(--color-foreground)]/40 hover:bg-[var(--color-surface-subtle)]"
              }`}
            >
              <span
                className={`min-w-9 text-3xl font-bold tabular-nums ${tile.countColor}`}
              >
                {countFor(tile.key)}
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1.5 text-sm font-semibold text-[var(--color-foreground)]">
                  <Icon className="h-4 w-4 shrink-0 opacity-75" aria-hidden="true" />
                  <span>{tile.title}</span>
                </div>
                <p className="mt-0.5 truncate text-xs text-[var(--color-muted-foreground)]">
                  {tile.description}
                </p>
              </div>
              <span className="ml-auto inline-flex items-center gap-0.5 text-xs font-medium text-[var(--color-muted-foreground)]">
                {isActive ? "Active" : "Filter"}
                <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
              </span>
            </button>
          );
        })}
      </div>
    </section>
  );
}

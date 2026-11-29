import { AlertCircle, AlertTriangle, Clock, FileText, Lock } from "lucide-react";
import type { BucketFilter, ContractListItem } from "../../api";
import { formatDate } from "../../utils/format";

interface ContractListProps {
  items: ContractListItem[];
  total: number;
  selectedId: string | null;
  activeSearch: string;
  activeBucket: BucketFilter | null;
  isLoading: boolean;
  isError: boolean;
  isLoadingMore: boolean;
  onSelect: (id: string) => void;
  onLoadMore: () => void;
  onClearSearch: () => void;
  onRetry: () => void;
}

function BucketBadge({ item }: { item: ContractListItem }) {
  if (item.bucket === "AT_RISK") {
    return (
      <span className="inline-flex items-center gap-1 rounded-[var(--radius-sm)] border border-[var(--color-danger-border)] bg-[var(--color-danger-bg)] px-2 py-0.5 text-[11px] font-semibold text-[var(--color-danger-fg)]">
        <AlertTriangle className="h-3 w-3" aria-hidden="true" />
        At risk
      </span>
    );
  }
  if (item.bucket === "DUE_SOON") {
    return (
      <span className="inline-flex items-center gap-1 rounded-[var(--radius-sm)] border border-[var(--color-warning-border)] bg-[var(--color-warning-bg)] px-2 py-0.5 text-[11px] font-semibold text-[var(--color-warning-fg)]">
        <Clock className="h-3 w-3" aria-hidden="true" />
        Due soon
      </span>
    );
  }
  if (item.bucket === "EXPIRED") {
    return (
      <span className="inline-flex items-center gap-1 rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-muted)] px-2 py-0.5 text-[11px] font-semibold text-[var(--color-muted-foreground)]">
        Expired
      </span>
    );
  }
  return null;
}

export function ContractList({
  items,
  total,
  selectedId,
  activeSearch,
  activeBucket,
  isLoading,
  isError,
  isLoadingMore,
  onSelect,
  onLoadMore,
  onClearSearch,
  onRetry,
}: ContractListProps) {
  const hasMore = items.length < total;

  return (
    <section
      aria-label="Contracts list"
      className="flex min-h-0 flex-col overflow-hidden rounded-[var(--radius-md)] border border-[var(--color-border)] bg-[var(--color-card)]"
    >
      <div className="flex items-center border-b border-[var(--color-border)] px-4 py-3 text-[11px] font-bold tracking-widest text-[var(--color-muted-foreground)] uppercase">
        <span>Contracts</span>
        <span className="ml-auto font-medium tracking-normal normal-case">
          {total} · sorted by notice deadline
        </span>
      </div>

      <div className="flex-1 overflow-y-auto">
        {isLoading ? (
          <div className="space-y-3 p-4">
            {[1, 2, 3, 4].map((n) => (
              <div
                key={n}
                className="h-18 animate-pulse rounded-[var(--radius-sm)] bg-[var(--color-muted)]"
              />
            ))}
          </div>
        ) : isError ? (
          <div className="flex h-full flex-col items-center justify-center p-6 text-center">
            <AlertCircle
              className="mb-2 h-8 w-8 text-[var(--color-destructive)]"
              aria-hidden="true"
            />
            <p className="text-sm font-semibold text-[var(--color-foreground)]">
              Contracts could not be loaded – Retry
            </p>
            <button
              type="button"
              onClick={onRetry}
              className="mt-3 cursor-pointer rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-card)] px-3.5 py-1.5 text-xs font-semibold text-[var(--color-foreground)] hover:bg-[var(--color-surface-subtle)] focus-visible:outline-2 focus-visible:outline-[var(--color-ring)]"
            >
              Retry
            </button>
          </div>
        ) : items.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center p-6 text-center">
            <FileText
              className="mb-2 h-8 w-8 text-[var(--color-muted-foreground)]"
              aria-hidden="true"
            />
            {activeSearch.trim().length >= 2 ? (
              <>
                <p className="text-sm font-semibold text-[var(--color-foreground)]">
                  No contracts match &apos;{activeSearch.trim()}&apos;
                </p>
                <button
                  type="button"
                  onClick={onClearSearch}
                  className="mt-3 cursor-pointer rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-card)] px-3.5 py-1.5 text-xs font-semibold text-[var(--color-accent-text)] hover:bg-[var(--color-accent-subtle)] focus-visible:outline-2 focus-visible:outline-[var(--color-ring)]"
                >
                  Clear search
                </button>
              </>
            ) : activeBucket ? (
              <p className="text-sm font-medium text-[var(--color-muted-foreground)]">
                No contracts in this group
              </p>
            ) : (
              <p className="text-sm font-medium text-[var(--color-muted-foreground)]">
                No contracts registered yet
              </p>
            )}
          </div>
        ) : (
          <ul className="divide-y divide-[var(--color-border)]">
            {items.map((item) => {
              const isSelected = item.id === selectedId;
              const isExpired = item.bucket === "EXPIRED";
              const deadlinePassed = !isExpired && item.days_to_notice < 0;

              return (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => onSelect(item.id)}
                    aria-current={isSelected ? "true" : undefined}
                    className={`flex w-full cursor-pointer items-start gap-2.5 px-4 py-3 text-left transition focus-visible:outline-2 focus-visible:outline-inset focus-visible:outline-[var(--color-ring)] ${
                      isSelected
                        ? "border-l-[3px] border-l-[var(--color-accent)] bg-[var(--color-accent-subtle)] pl-[13px]"
                        : "hover:bg-[var(--color-surface-subtle)]"
                    } ${isExpired ? "opacity-75" : ""}`}
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5">
                        <span className="truncate text-sm font-semibold text-[var(--color-foreground)]">
                          {item.supplier_name}
                        </span>
                        {item.confidential && (
                          <span
                            className="inline-flex shrink-0 items-center gap-1 rounded-[var(--radius-sm)] border border-[var(--color-warning-border)] bg-[var(--color-warning-bg)] px-1.5 py-0.5 text-[10px] font-semibold text-[var(--color-warning-fg)]"
                            title="Confidential contract"
                          >
                            <Lock className="h-2.5 w-2.5" aria-hidden="true" />
                            Confidential
                          </span>
                        )}
                      </div>
                      <div className="mt-0.5 truncate text-xs text-[var(--color-muted-foreground)]">
                        {item.title} · {item.contract_ref}
                      </div>
                      <div className="mt-1.5 text-xs text-[var(--color-muted-foreground)]">
                        {isExpired ? (
                          <span>Notice {formatDate(item.notice_deadline)}</span>
                        ) : deadlinePassed ? (
                          <span className="font-semibold text-[var(--color-destructive)]">
                            Notice passed {Math.abs(item.days_to_notice)} days ago
                          </span>
                        ) : (
                          <span>
                            Notice {formatDate(item.notice_deadline)} ·{" "}
                            <strong
                              className={
                                item.bucket === "AT_RISK"
                                  ? "text-[var(--color-destructive)]"
                                  : "font-semibold text-[var(--color-foreground)]"
                              }
                            >
                              {item.days_to_notice} days
                            </strong>
                          </span>
                        )}
                      </div>
                    </div>

                    <div className="flex shrink-0 flex-col items-end gap-1">
                      <BucketBadge item={item} />
                      {item.awaiting_me && (
                        <span className="inline-flex items-center rounded-[var(--radius-sm)] border border-[var(--color-info-border)] bg-[var(--color-info-bg)] px-2 py-0.5 text-[11px] font-semibold text-[var(--color-info-fg)]">
                          Awaiting me
                        </span>
                      )}
                    </div>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {hasMore && (
        <div className="border-t border-[var(--color-border)] bg-[var(--color-surface-subtle)] px-4 py-2.5 text-center">
          <button
            type="button"
            disabled={isLoadingMore}
            onClick={onLoadMore}
            className="w-full cursor-pointer rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-card)] px-3 py-1.5 text-xs font-semibold text-[var(--color-foreground)] hover:bg-[var(--color-surface-subtle)] disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-[var(--color-ring)]"
          >
            {isLoadingMore
              ? "Loading..."
              : `Load more (${items.length} of ${total})`}
          </button>
        </div>
      )}
    </section>
  );
}

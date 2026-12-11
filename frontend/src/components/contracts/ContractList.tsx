import { AlertCircle, AlertTriangle, Clock, FileText, Lock } from "lucide-react";
import type { BucketFilter, ContractListItem } from "../../api";
import { formatDate } from "../../utils/format";

interface ContractListProps {
  items: ContractListItem[];
  total: number;
  selectedId: string | null;
  activeSearch: string;
  activeBucket: BucketFilter | null;
  emptyMessage?: string;
  isLoading: boolean;
  isError: boolean;
  isLoadingMore: boolean;
  onSelect: (id: string) => void;
  onOpenContract?: (id: string) => void;
  onLoadMore: () => void;
  onClearSearch: () => void;
  onRetry: () => void;
  openRenewalContractIds?: Set<string>;
}

function BucketBadge({ item }: { item: ContractListItem }) {
  if (item.bucket === "AT_RISK") {
    return (
      <span className="inline-flex items-center gap-1 rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-2 py-0.5 text-[11px] font-semibold text-(--color-danger-fg)">
        <AlertTriangle className="h-3 w-3" aria-hidden="true" />
        At risk
      </span>
    );
  }
  if (item.bucket === "DUE_SOON") {
    return (
      <span className="inline-flex items-center gap-1 rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) px-2 py-0.5 text-[11px] font-semibold text-(--color-warning-fg)">
        <Clock className="h-3 w-3" aria-hidden="true" />
        Due soon
      </span>
    );
  }
  if (item.bucket === "EXPIRED") {
    return (
      <span className="inline-flex items-center gap-1 rounded-sm border border-(--color-border) bg-(--color-muted) px-2 py-0.5 text-[11px] font-semibold text-(--color-muted-foreground)">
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
  emptyMessage,
  isLoading,
  isError,
  isLoadingMore,
  onSelect,
  onOpenContract,
  onLoadMore,
  onClearSearch,
  onRetry,
  openRenewalContractIds,
}: ContractListProps) {
  const hasMore = items.length < total;

  return (
    <section
      aria-label="Contracts list"
      className="flex min-h-0 flex-col overflow-hidden rounded-md border border-(--color-border) bg-(--color-card)"
    >
      <div className="flex items-center border-b border-(--color-border) px-4 py-3 text-[11px] font-bold tracking-widest text-(--color-muted-foreground) uppercase">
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
                className="h-18 animate-pulse rounded-sm bg-(--color-muted)"
              />
            ))}
          </div>
        ) : isError ? (
          <div className="flex h-full flex-col items-center justify-center p-6 text-center">
            <AlertCircle
              className="mb-2 h-8 w-8 text-(--color-destructive)"
              aria-hidden="true"
            />
            <p className="text-sm font-semibold text-(--color-foreground)">
              Contracts could not be loaded – Retry
            </p>
            <button
              type="button"
              onClick={onRetry}
              className="mt-3 cursor-pointer rounded-sm border border-(--color-border) bg-(--color-card) px-3.5 py-1.5 text-xs font-semibold text-(--color-foreground) hover:bg-(--color-surface-subtle) focus-visible:outline-2 focus-visible:outline-(--color-ring)"
            >
              Retry
            </button>
          </div>
        ) : items.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center p-6 text-center">
            <FileText
              className="mb-2 h-8 w-8 text-(--color-muted-foreground)"
              aria-hidden="true"
            />
            {activeSearch.trim().length >= 2 ? (
              <>
                <p className="text-sm font-semibold text-(--color-foreground)">
                  No contracts match &apos;{activeSearch.trim()}&apos;
                </p>
                <button
                  type="button"
                  onClick={onClearSearch}
                  className="mt-3 cursor-pointer rounded-sm border border-(--color-border) bg-(--color-card) px-3.5 py-1.5 text-xs font-semibold text-(--color-accent-text) hover:bg-(--color-accent-subtle) focus-visible:outline-2 focus-visible:outline-(--color-ring)"
                >
                  Clear search
                </button>
              </>
            ) : activeBucket ? (
              <p className="text-sm font-medium text-(--color-muted-foreground)">
                {emptyMessage ?? "No contracts in this group"}
              </p>
            ) : (
              <p className="text-sm font-medium text-(--color-muted-foreground)">
                No contracts registered yet
              </p>
            )}
          </div>
        ) : (
          <ul className="divide-y divide-(--color-border)">
            {items.map((item) => {
              const isSelected = item.id === selectedId;
              const isExpired = item.bucket === "EXPIRED";
              const deadlinePassed = !isExpired && item.days_to_notice < 0;

              return (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => onSelect(item.id)}
                    onDoubleClick={() => onOpenContract?.(item.id)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && onOpenContract) {
                        e.preventDefault();
                        onOpenContract(item.id);
                      }
                    }}
                    aria-current={isSelected ? "true" : undefined}
                    className={`flex w-full cursor-pointer items-start gap-2.5 px-4 py-3 text-left transition focus-visible:outline-2 focus-visible:outline-inset focus-visible:outline-(--color-ring) ${
                      isSelected
                        ? "border-l-[3px] border-l-(--color-accent) bg-(--color-accent-subtle) pl-[13px]"
                        : "hover:bg-(--color-surface-subtle)"
                    } ${isExpired ? "opacity-75" : ""}`}
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5">
                        <span className="truncate text-sm font-semibold text-(--color-foreground)">
                          {item.supplier_name}
                        </span>
                        {item.confidential && (
                          <span
                            className="inline-flex shrink-0 items-center gap-1 rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) px-1.5 py-0.5 text-[10px] font-semibold text-(--color-warning-fg)"
                            title="Confidential contract"
                          >
                            <Lock className="h-2.5 w-2.5" aria-hidden="true" />
                            Confidential
                          </span>
                        )}
                        {item.setup_incomplete && (
                          <span
                            className="inline-flex shrink-0 items-center rounded-sm border border-(--color-info-border) bg-(--color-info-bg) px-1.5 py-0.5 text-[10px] font-semibold text-(--color-info-fg)"
                            title="This contract has no document or no approvers yet"
                          >
                            Setup incomplete
                          </span>
                        )}
                        {openRenewalContractIds?.has(item.id) && (
                          <span
                            className="inline-flex shrink-0 items-center rounded-sm border border-(--color-info-border) bg-(--color-info-bg) px-1.5 py-0.5 text-[10px] font-semibold text-(--color-info-fg)"
                            title="An open renewal case is active for this contract"
                          >
                            Renewal open
                          </span>
                        )}
                      </div>
                      <div className="mt-0.5 truncate text-xs text-(--color-muted-foreground)">
                        {item.title} · {item.contract_ref}
                      </div>
                      <div className="mt-1.5 text-xs text-(--color-muted-foreground)">
                        {isExpired ? (
                          <span>Notice {formatDate(item.notice_deadline)}</span>
                        ) : deadlinePassed ? (
                          <span className="font-semibold text-(--color-destructive)">
                            Notice passed {Math.abs(item.days_to_notice)} days ago
                          </span>
                        ) : (
                          <span>
                            Notice {formatDate(item.notice_deadline)} ·{" "}
                            <strong
                              className={
                                item.bucket === "AT_RISK"
                                  ? "text-(--color-destructive)"
                                  : "font-semibold text-(--color-foreground)"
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
                        <span className="inline-flex items-center rounded-sm border border-(--color-info-border) bg-(--color-info-bg) px-2 py-0.5 text-[11px] font-semibold text-(--color-info-fg)">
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
        <div className="border-t border-(--color-border) bg-(--color-surface-subtle) px-4 py-2.5 text-center">
          <button
            type="button"
            disabled={isLoadingMore}
            onClick={onLoadMore}
            className="w-full cursor-pointer rounded-sm border border-(--color-border) bg-(--color-card) px-3 py-1.5 text-xs font-semibold text-(--color-foreground) hover:bg-(--color-surface-subtle) disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-(--color-ring)"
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

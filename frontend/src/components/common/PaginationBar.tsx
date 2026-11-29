const DEFAULT_PAGE_SIZE_OPTIONS = [10, 25, 50, 100] as const;

interface PaginationBarProps {
  page: number;
  pageSize: number;
  total: number;
  itemLabel: string;
  isFetching?: boolean;
  pageSizeOptions?: readonly number[];
  onPageChange: (nextPage: number) => void;
  onPageSizeChange: (nextSize: number) => void;
}

type PageToken = number | "ellipsis-left" | "ellipsis-right";

function buildPageTokens(currentPage: number, totalPages: number): PageToken[] {
  if (totalPages <= 7) {
    return Array.from({ length: totalPages }, (_, i) => i + 1);
  }

  const tokens: PageToken[] = [1];
  const windowStart = Math.max(2, currentPage - 1);
  const windowEnd = Math.min(totalPages - 1, currentPage + 1);

  if (windowStart > 2) {
    tokens.push("ellipsis-left");
  }
  for (let p = windowStart; p <= windowEnd; p += 1) {
    tokens.push(p);
  }
  if (windowEnd < totalPages - 1) {
    tokens.push("ellipsis-right");
  }
  tokens.push(totalPages);
  return tokens;
}

/** Server-side table pagination footer with rows-per-page selector and page links. */
export function PaginationBar({
  page,
  pageSize,
  total,
  itemLabel,
  isFetching = false,
  pageSizeOptions = DEFAULT_PAGE_SIZE_OPTIONS,
  onPageChange,
  onPageSizeChange,
}: PaginationBarProps) {
  if (total <= 0) {
    return null;
  }

  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const safePage = Math.min(Math.max(1, page), totalPages);
  const startItem = (safePage - 1) * pageSize + 1;
  const endItem = Math.min(safePage * pageSize, total);
  const tokens = buildPageTokens(safePage, totalPages);

  return (
    <nav
      aria-label="Table pagination"
      className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--color-border)] px-5 py-3 text-xs text-[var(--color-muted-foreground)]"
    >
      <div className="flex flex-wrap items-center gap-3">
        <span>
          Showing {startItem}–{endItem} of {total} {itemLabel}
        </span>
        {isFetching && (
          <span className="text-[11px] font-medium text-[var(--color-accent-text)]">
            Loading page...
          </span>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <label className="flex items-center gap-2">
          <span>Rows per page</span>
          <select
            aria-label="Rows per page"
            value={pageSize}
            onChange={(e) => onPageSizeChange(Number(e.target.value))}
            className="h-7.5 cursor-pointer rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-card)] px-2 text-xs text-[var(--color-foreground)] focus:border-[var(--color-ring)] focus:outline-2 focus:outline-[var(--color-ring)]"
          >
            {pageSizeOptions.map((opt) => (
              <option key={opt} value={opt}>
                {opt}
              </option>
            ))}
          </select>
        </label>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            disabled={safePage <= 1 || isFetching}
            onClick={() => onPageChange(Math.max(1, safePage - 1))}
            className="cursor-pointer rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-card)] px-2.5 py-1 font-semibold text-[var(--color-foreground)] hover:bg-[var(--color-surface-subtle)] disabled:cursor-not-allowed disabled:opacity-50"
          >
            Previous
          </button>

          {tokens.map((token) =>
            typeof token === "number" ? (
              <button
                key={token}
                type="button"
                aria-label={`Page ${token}`}
                aria-current={token === safePage ? "page" : undefined}
                disabled={isFetching && token !== safePage}
                onClick={() => onPageChange(token)}
                className={`min-w-7 cursor-pointer rounded-[var(--radius-sm)] border px-2 py-1 font-semibold transition ${
                  token === safePage
                    ? "border-[var(--color-primary)] bg-[var(--color-primary)] text-[var(--color-on-primary)]"
                    : "border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-foreground)] hover:bg-[var(--color-surface-subtle)] disabled:opacity-50"
                }`}
              >
                {token}
              </button>
            ) : (
              <span
                key={token}
                className="px-1 text-[var(--color-muted-foreground)]"
                aria-hidden="true"
              >
                …
              </span>
            ),
          )}

          <button
            type="button"
            disabled={safePage >= totalPages || isFetching}
            onClick={() => onPageChange(Math.min(totalPages, safePage + 1))}
            className="cursor-pointer rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-card)] px-2.5 py-1 font-semibold text-[var(--color-foreground)] hover:bg-[var(--color-surface-subtle)] disabled:cursor-not-allowed disabled:opacity-50"
          >
            Next
          </button>
        </div>
      </div>
    </nav>
  );
}

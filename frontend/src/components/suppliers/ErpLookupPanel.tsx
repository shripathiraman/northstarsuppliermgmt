import { Database, Search } from "lucide-react";
import { useState } from "react";
import { searchErpSuppliers, type ErpSupplier } from "../../api";
import { formatApiError } from "../../utils/format";

interface ErpLookupPanelProps {
  onSelect: (record: ErpSupplier) => void;
}

/** Search the simulated ERP supplier master and copy a record into the form (Q55, Q81). */
export function ErpLookupPanel({ onSelect }: ErpLookupPanelProps) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<ErpSupplier[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function runSearch() {
    setLoading(true);
    setError(null);
    try {
      setResults(await searchErpSuppliers(query));
    } catch (err: unknown) {
      setResults(null);
      setError(formatApiError(err, "ERP lookup failed."));
    } finally {
      setLoading(false);
    }
  }

  return (
    <section
      aria-label="Look up in ERP"
      className="rounded-sm border border-(--color-border) bg-(--color-surface-subtle) p-3"
    >
      <div className="flex items-center gap-1.5 text-xs font-semibold text-(--color-foreground)">
        <Database className="h-3.5 w-3.5" aria-hidden="true" />
        Look up in ERP <span className="font-normal text-(--color-muted-foreground)">(simulated)</span>
      </div>
      <div className="mt-2 flex gap-2">
        <label htmlFor="erp-search" className="sr-only">
          Search ERP by supplier name or ERP reference
        </label>
        <input
          id="erp-search"
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              void runSearch();
            }
          }}
          placeholder="Supplier name or ERP reference"
          className="h-9 flex-1 rounded-sm border border-(--color-border) bg-(--color-card) px-3 text-sm text-(--color-foreground)"
        />
        <button
          type="button"
          onClick={() => void runSearch()}
          disabled={loading}
          className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-sm border border-(--color-border) bg-(--color-card) px-3 text-xs font-semibold text-(--color-foreground) hover:bg-(--color-muted) disabled:cursor-not-allowed disabled:opacity-60"
        >
          <Search className="h-3.5 w-3.5" aria-hidden="true" />
          {loading ? "Searching..." : "Search ERP"}
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="mt-2 flex flex-wrap items-center gap-2 text-xs font-medium text-(--color-danger-fg)"
        >
          <span>{error} You can still enter the supplier manually; it will be marked Unverified.</span>
          <button
            type="button"
            onClick={() => void runSearch()}
            className="cursor-pointer rounded-sm border border-(--color-danger-border) bg-(--color-card) px-2 py-0.5 font-semibold"
          >
            Retry
          </button>
        </div>
      )}

      {results !== null && results.length === 0 && (
        <p className="mt-2 text-xs text-(--color-muted-foreground)">No ERP supplier matches.</p>
      )}

      {results !== null && results.length > 0 && (
        <ul className="mt-2 max-h-40 space-y-1 overflow-y-auto" aria-label="ERP results">
          {results.map((r) => (
            <li key={r.erp_reference}>
              <button
                type="button"
                disabled={r.already_registered}
                onClick={() => onSelect(r)}
                className="flex w-full cursor-pointer items-center justify-between gap-2 rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 py-1.5 text-left text-xs hover:bg-(--color-muted) disabled:cursor-not-allowed disabled:opacity-60"
              >
                <span>
                  <span className="font-semibold">{r.name}</span> · {r.country} · {r.category}
                </span>
                <span className="shrink-0 text-(--color-muted-foreground)">
                  {r.already_registered
                    ? `Already registered as ${r.supplier_code}`
                    : r.erp_reference}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

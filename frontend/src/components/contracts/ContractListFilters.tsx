import {
  ArrowDown,
  ArrowUp,
  Download,
  Filter,
  RotateCcw,
  UserCheck,
  X,
} from "lucide-react";
import { useState } from "react";
import type { ContractCategory, ContractStatus, Supplier, UserSummary } from "../../api";
import { formatContractCategory, formatContractStatus } from "../../utils/format";
import {
  SearchableSelect,
  type SearchableSelectOption,
} from "../common/SearchableSelect";

export interface ContractFilterState {
  status: ContractStatus[];
  category: ContractCategory[];
  supplierId: string;
  ownerId: string;
  mine: boolean;
  valueMin: string;
  valueMax: string;
  sort: "notice_deadline" | "expiry_date" | "value" | "title" | "updated_at";
  order: "asc" | "desc";
}

export const DEFAULT_CONTRACT_FILTERS: ContractFilterState = {
  status: [],
  category: [],
  supplierId: "",
  ownerId: "",
  mine: false,
  valueMin: "",
  valueMax: "",
  sort: "notice_deadline",
  order: "asc",
};

const ALL_STATUSES: ContractStatus[] = [
  "DRAFT",
  "IN_REVIEW",
  "APPROVED",
  "SIGNED",
  "ACTIVE",
  "TERMINATED",
];

const ALL_CATEGORIES: ContractCategory[] = [
  "IT_SERVICES",
  "SOFTWARE",
  "CLOUD_HOSTING",
  "FACILITIES",
  "CONSULTING",
  "LOGISTICS",
  "PRINTING",
  "EQUIPMENT",
  "OTHER",
];

const SORT_OPTIONS: { value: ContractFilterState["sort"]; label: string }[] = [
  { value: "notice_deadline", label: "Notice deadline" },
  { value: "expiry_date", label: "Expiry date" },
  { value: "value", label: "Value" },
  { value: "title", label: "Title" },
  { value: "updated_at", label: "Last updated" },
];

export function parseContractFiltersFromSearch(
  search: string,
): ContractFilterState {
  const params = new URLSearchParams(search);
  const status = params
    .getAll("status")
    .filter((s): s is ContractStatus =>
      ALL_STATUSES.includes(s as ContractStatus),
    );
  const category = params
    .getAll("category")
    .filter((c): c is ContractCategory =>
      ALL_CATEGORIES.includes(c as ContractCategory),
    );
  const sortRaw = params.get("sort");
  const sort = SORT_OPTIONS.some((o) => o.value === sortRaw)
    ? (sortRaw as ContractFilterState["sort"])
    : "notice_deadline";
  const order = params.get("order") === "desc" ? "desc" : "asc";
  return {
    status,
    category,
    supplierId: params.get("supplier_id") ?? "",
    ownerId: params.get("owner_id") ?? "",
    mine: params.get("mine") === "true",
    valueMin: params.get("value_min") ?? "",
    valueMax: params.get("value_max") ?? "",
    sort,
    order,
  };
}

export function serializeContractFiltersToSearch(
  filters: ContractFilterState,
): string {
  const params = new URLSearchParams();
  for (const s of filters.status) params.append("status", s);
  for (const c of filters.category) params.append("category", c);
  if (filters.supplierId) params.set("supplier_id", filters.supplierId);
  if (filters.ownerId) params.set("owner_id", filters.ownerId);
  if (filters.mine) params.set("mine", "true");
  if (filters.valueMin.trim()) params.set("value_min", filters.valueMin.trim());
  if (filters.valueMax.trim()) params.set("value_max", filters.valueMax.trim());
  if (filters.sort !== "notice_deadline") params.set("sort", filters.sort);
  if (filters.order !== "asc") params.set("order", filters.order);
  return params.toString();
}

interface ContractListFiltersProps {
  filters: ContractFilterState;
  suppliers: Supplier[];
  owners: UserSummary[];
  exporting: boolean;
  onChange: (next: ContractFilterState) => void;
  onExportCsv: () => void;
}

export function ContractListFilters({
  filters,
  suppliers,
  owners,
  exporting,
  onChange,
  onExportCsv,
}: ContractListFiltersProps) {
  const [expanded, setExpanded] = useState(false);

  const supplierOptions: SearchableSelectOption[] = suppliers.map((s) => ({
    value: s.id,
    label: `${s.name} (${s.supplier_code})`,
    displayLabel: s.name,
  }));

  const ownerOptions: SearchableSelectOption[] = owners.map((u) => ({
    value: u.id,
    label: u.full_name,
    displayLabel: u.full_name,
  }));

  const activeCount =
    filters.status.length +
    filters.category.length +
    (filters.supplierId ? 1 : 0) +
    (filters.ownerId ? 1 : 0) +
    (filters.mine ? 1 : 0) +
    (filters.valueMin ? 1 : 0) +
    (filters.valueMax ? 1 : 0);

  function toggleStatus(s: ContractStatus) {
    const exists = filters.status.includes(s);
    onChange({
      ...filters,
      status: exists
        ? filters.status.filter((x) => x !== s)
        : [...filters.status, s],
    });
  }

  function toggleCategory(c: ContractCategory) {
    const exists = filters.category.includes(c);
    onChange({
      ...filters,
      category: exists
        ? filters.category.filter((x) => x !== c)
        : [...filters.category, c],
    });
  }

  const supplierNameMap = new Map(suppliers.map((s) => [s.id, s.name]));
  const ownerNameMap = new Map(owners.map((o) => [o.id, o.full_name]));

  return (
    <section
      aria-label="Contract filters and export"
      className="flex flex-col gap-2.5 rounded-md border border-(--color-border) bg-(--color-card) px-4 py-3"
    >
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => setExpanded((v) => !v)}
          aria-expanded={expanded}
          className="inline-flex h-8.5 cursor-pointer items-center gap-1.5 rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-3 text-xs font-semibold text-(--color-foreground) hover:bg-(--color-muted) focus-visible:outline-2 focus-visible:outline-(--color-ring)"
        >
          <Filter className="h-3.5 w-3.5" aria-hidden="true" />
          Filters{activeCount > 0 ? ` (${activeCount})` : ""}
        </button>

        <button
          type="button"
          aria-pressed={filters.mine}
          onClick={() => onChange({ ...filters, mine: !filters.mine })}
          className={`inline-flex h-8.5 cursor-pointer items-center gap-1.5 rounded-sm border px-3 text-xs font-semibold focus-visible:outline-2 focus-visible:outline-(--color-ring) ${
            filters.mine
              ? "border-(--color-accent) bg-(--color-accent-subtle) text-(--color-accent-text)"
              : "border-(--color-border) bg-(--color-card) text-(--color-foreground) hover:bg-(--color-surface-subtle)"
          }`}
        >
          <UserCheck className="h-3.5 w-3.5" aria-hidden="true" />
          Owned by me
        </button>

        <div className="ml-auto flex flex-wrap items-center gap-2">
          <label
            htmlFor="contract-sort-select"
            className="text-xs font-medium text-(--color-muted-foreground)"
          >
            Sort
          </label>
          <select
            id="contract-sort-select"
            value={filters.sort}
            onChange={(e) =>
              onChange({
                ...filters,
                sort: e.target.value as ContractFilterState["sort"],
              })
            }
            className="h-8.5 cursor-pointer rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 text-xs font-semibold text-(--color-foreground) focus-visible:outline-2 focus-visible:outline-(--color-ring)"
          >
            {SORT_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>

          <button
            type="button"
            aria-label={`Sort order: ${filters.order === "asc" ? "ascending" : "descending"}`}
            onClick={() =>
              onChange({
                ...filters,
                order: filters.order === "asc" ? "desc" : "asc",
              })
            }
            className="inline-flex h-8.5 cursor-pointer items-center gap-1 rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 text-xs font-semibold text-(--color-foreground) hover:bg-(--color-surface-subtle) focus-visible:outline-2 focus-visible:outline-(--color-ring)"
          >
            {filters.order === "asc" ? (
              <ArrowUp className="h-3.5 w-3.5" aria-hidden="true" />
            ) : (
              <ArrowDown className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            {filters.order === "asc" ? "Asc" : "Desc"}
          </button>

          <button
            type="button"
            disabled={exporting}
            onClick={onExportCsv}
            className="inline-flex h-8.5 cursor-pointer items-center gap-1.5 rounded-sm border border-(--color-border) bg-(--color-card) px-3 text-xs font-semibold text-(--color-foreground) hover:bg-(--color-surface-subtle) disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-(--color-ring)"
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            {exporting ? "Exporting..." : "Export CSV"}
          </button>
        </div>
      </div>

      {expanded && (
        <div className="space-y-3 border-t border-(--color-border) pt-3">
          <div>
            <p className="mb-1.5 text-[11px] font-bold tracking-wider text-(--color-muted-foreground) uppercase">
              Status
            </p>
            <div className="flex flex-wrap gap-1.5">
              {ALL_STATUSES.map((s) => {
                const active = filters.status.includes(s);
                return (
                  <button
                    key={s}
                    type="button"
                    aria-pressed={active}
                    onClick={() => toggleStatus(s)}
                    className={`cursor-pointer rounded-sm border px-2.5 py-1 text-xs font-semibold focus-visible:outline-2 focus-visible:outline-(--color-ring) ${
                      active
                        ? "border-(--color-accent) bg-(--color-accent-subtle) text-(--color-accent-text)"
                        : "border-(--color-border) bg-(--color-surface-subtle) text-(--color-foreground) hover:bg-(--color-muted)"
                    }`}
                  >
                    {formatContractStatus(s, false)}
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <p className="mb-1.5 text-[11px] font-bold tracking-wider text-(--color-muted-foreground) uppercase">
              Category
            </p>
            <div className="flex flex-wrap gap-1.5">
              {ALL_CATEGORIES.map((c) => {
                const active = filters.category.includes(c);
                return (
                  <button
                    key={c}
                    type="button"
                    aria-pressed={active}
                    onClick={() => toggleCategory(c)}
                    className={`cursor-pointer rounded-sm border px-2.5 py-1 text-xs font-semibold focus-visible:outline-2 focus-visible:outline-(--color-ring) ${
                      active
                        ? "border-(--color-accent) bg-(--color-accent-subtle) text-(--color-accent-text)"
                        : "border-(--color-border) bg-(--color-surface-subtle) text-(--color-foreground) hover:bg-(--color-muted)"
                    }`}
                  >
                    {formatContractCategory(c)}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <label
                htmlFor="filter-supplier"
                className="mb-1 block text-[11px] font-bold tracking-wider text-(--color-muted-foreground) uppercase"
              >
                Supplier
              </label>
              <SearchableSelect
                id="filter-supplier"
                value={filters.supplierId}
                options={supplierOptions}
                onChange={(val) => onChange({ ...filters, supplierId: val })}
                placeholder="All suppliers"
                listboxLabel="Filter by supplier"
                allowEmpty
                compact
              />
            </div>

            <div>
              <label
                htmlFor="filter-owner"
                className="mb-1 block text-[11px] font-bold tracking-wider text-(--color-muted-foreground) uppercase"
              >
                Owner
              </label>
              <SearchableSelect
                id="filter-owner"
                value={filters.ownerId}
                options={ownerOptions}
                onChange={(val) => onChange({ ...filters, ownerId: val })}
                placeholder="All owners"
                listboxLabel="Filter by owner"
                allowEmpty
                compact
              />
            </div>

            <div>
              <label
                htmlFor="filter-value-min"
                className="mb-1 block text-[11px] font-bold tracking-wider text-(--color-muted-foreground) uppercase"
              >
                Min value
              </label>
              <input
                id="filter-value-min"
                type="number"
                min="0"
                value={filters.valueMin}
                onChange={(e) => onChange({ ...filters, valueMin: e.target.value })}
                placeholder="0"
                className="h-9 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 text-xs text-(--color-foreground) focus-visible:outline-2 focus-visible:outline-(--color-ring)"
              />
            </div>

            <div>
              <label
                htmlFor="filter-value-max"
                className="mb-1 block text-[11px] font-bold tracking-wider text-(--color-muted-foreground) uppercase"
              >
                Max value
              </label>
              <input
                id="filter-value-max"
                type="number"
                min="0"
                value={filters.valueMax}
                onChange={(e) => onChange({ ...filters, valueMax: e.target.value })}
                placeholder="Any"
                className="h-9 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 text-xs text-(--color-foreground) focus-visible:outline-2 focus-visible:outline-(--color-ring)"
              />
            </div>
          </div>
        </div>
      )}

      {/* Active filter chips */}
      {activeCount > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 border-t border-(--color-border) pt-2">
          {filters.mine && (
            <FilterChip
              label="Owned by me"
              onRemove={() => onChange({ ...filters, mine: false })}
            />
          )}
          {filters.status.map((s) => (
            <FilterChip
              key={`st-${s}`}
              label={`Status: ${formatContractStatus(s, false)}`}
              onRemove={() => toggleStatus(s)}
            />
          ))}
          {filters.category.map((c) => (
            <FilterChip
              key={`cat-${c}`}
              label={`Category: ${formatContractCategory(c)}`}
              onRemove={() => toggleCategory(c)}
            />
          ))}
          {filters.supplierId && (
            <FilterChip
              label={`Supplier: ${supplierNameMap.get(filters.supplierId) ?? filters.supplierId}`}
              onRemove={() => onChange({ ...filters, supplierId: "" })}
            />
          )}
          {filters.ownerId && (
            <FilterChip
              label={`Owner: ${ownerNameMap.get(filters.ownerId) ?? filters.ownerId}`}
              onRemove={() => onChange({ ...filters, ownerId: "" })}
            />
          )}
          {filters.valueMin && (
            <FilterChip
              label={`Min: ${filters.valueMin}`}
              onRemove={() => onChange({ ...filters, valueMin: "" })}
            />
          )}
          {filters.valueMax && (
            <FilterChip
              label={`Max: ${filters.valueMax}`}
              onRemove={() => onChange({ ...filters, valueMax: "" })}
            />
          )}
          <button
            type="button"
            onClick={() =>
              onChange({
                ...DEFAULT_CONTRACT_FILTERS,
                sort: filters.sort,
                order: filters.order,
              })
            }
            className="inline-flex cursor-pointer items-center gap-1 px-2 py-0.5 text-xs font-semibold text-(--color-accent-text) hover:underline focus-visible:outline-2 focus-visible:outline-(--color-ring)"
          >
            <RotateCcw className="h-3 w-3" aria-hidden="true" />
            Clear all
          </button>
        </div>
      )}
    </section>
  );
}

function FilterChip({
  label,
  onRemove,
}: {
  label: string;
  onRemove: () => void;
}) {
  return (
    <span className="inline-flex items-center gap-1 rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-2 py-0.5 text-xs font-medium text-(--color-foreground)">
      {label}
      <button
        type="button"
        aria-label={`Remove ${label}`}
        onClick={onRemove}
        className="cursor-pointer rounded-sm p-0.5 text-(--color-muted-foreground) hover:text-(--color-foreground)"
      >
        <X className="h-3 w-3" aria-hidden="true" />
      </button>
    </span>
  );
}

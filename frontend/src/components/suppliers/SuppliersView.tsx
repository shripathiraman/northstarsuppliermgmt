import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { AlertTriangle, Building2, Pencil, Plus, Search } from "lucide-react";
import { useEffect, useState } from "react";
import {
  ApiError,
  fetchSuppliers,
  updateSupplier,
  withRequestConcurrency,
  type Supplier,
  type SupplierRisk,
  type SupplierStatus,
} from "../../api";
import { isStaleVersionError } from "../../utils/concurrency";
import { getCountryName } from "../../utils/countries";
import { usePagedSearch } from "../../utils/useDebouncedValue";
import { PaginationBar } from "../common/PaginationBar";
import { QuickSupplierModal } from "./QuickSupplierModal";

interface SuppliersViewProps {
  canWrite: boolean;
  onOpenSupplier?: (supplierId: string) => void;
}

export function SuppliersView({
  canWrite,
  onOpenSupplier,
}: SuppliersViewProps) {
  const queryClient = useQueryClient();
  const {
    search,
    setSearch,
    debouncedSearch,
    page,
    setPage,
    pageSize,
    setPageSize,
  } = usePagedSearch(25, 250);
  const [statusFilter, setStatusFilter] = useState<SupplierStatus | "ALL">(
    "ALL",
  );
  const [riskFilter, setRiskFilter] = useState<SupplierRisk | "ALL">("ALL");
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [editingSupplier, setEditingSupplier] = useState<Supplier | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const suppliersQuery = useQuery({
    queryKey: [
      "suppliers",
      debouncedSearch,
      statusFilter,
      riskFilter,
      page,
      pageSize,
    ],
    queryFn: () =>
      fetchSuppliers({
        q: debouncedSearch || undefined,
        status: statusFilter === "ALL" ? undefined : statusFilter,
        risk: riskFilter === "ALL" ? undefined : riskFilter,
        page,
        size: pageSize,
      }),
    placeholderData: keepPreviousData,
  });

  const toggleStatusMutation = useMutation({
    mutationFn: (sup: Supplier) =>
      withRequestConcurrency({ ifMatch: sup.version }, () =>
        updateSupplier(sup.id, {
          status: sup.status === "ACTIVE" ? "INACTIVE" : "ACTIVE",
        }),
      ),
    onMutate: () => {
      setActionError(null);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["suppliers"] });
    },
    onError: (err: unknown) => {
      if (isStaleVersionError(err)) {
        void queryClient.invalidateQueries({ queryKey: ["suppliers"] });
      }
      if (err instanceof ApiError) {
        setActionError(err.message);
      } else {
        setActionError("Unable to update supplier status. Please try again.");
      }
    },
  });

  const items = suppliersQuery.data?.items ?? [];
  const total = suppliersQuery.data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  useEffect(() => {
    if (
      suppliersQuery.data &&
      !suppliersQuery.isPlaceholderData &&
      total > 0 &&
      page > totalPages
    ) {
      setPage(totalPages);
    }
  }, [
    suppliersQuery.data,
    suppliersQuery.isPlaceholderData,
    total,
    page,
    totalPages,
    setPage,
  ]);

  return (
    <div className="flex min-h-0 flex-1 flex-col p-4 sm:p-6">
      <div className="mx-auto flex min-h-0 w-full max-w-6xl flex-1 flex-col rounded-md border border-(--color-border) bg-(--color-card)">
        <div className="flex flex-wrap items-center gap-3 border-b border-(--color-border) px-5 py-4">
          <div className="flex items-center gap-2.5">
            <Building2 className="h-5 w-5 text-(--color-primary)" aria-hidden="true" />
            <div>
              <h1 className="text-lg font-bold tracking-tight text-(--color-foreground)">
                Suppliers
              </h1>
              <p className="text-xs text-(--color-muted-foreground)">
                Registered supplier records linked to contracts
              </p>
            </div>
          </div>

          <div className="ml-auto flex flex-wrap items-center gap-2.5">
            <div className="relative">
              <Search
                className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-(--color-muted-foreground)"
                aria-hidden="true"
              />
              <input
                type="search"
                aria-label="Search suppliers"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search name or SUP code"
                className="h-8.5 rounded-sm border border-(--color-border) bg-(--color-card) pl-8 pr-3 text-xs text-(--color-foreground) placeholder:text-(--color-muted-foreground) focus:border-(--color-ring) focus:outline-2 focus:outline-(--color-ring)"
              />
            </div>

            <select
              aria-label="Filter supplier status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value as SupplierStatus | "ALL");
                setPage(1);
              }}
              className="h-8.5 cursor-pointer rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 text-xs text-(--color-foreground)"
            >
              <option value="ALL">All statuses</option>
              <option value="ONBOARDING">Onboarding</option>
              <option value="ACTIVE">Active</option>
              <option value="BLOCKED">Blocked</option>
              <option value="INACTIVE">Inactive</option>
            </select>

            <select
              aria-label="Filter supplier risk"
              value={riskFilter}
              onChange={(e) => {
                setRiskFilter(e.target.value as SupplierRisk | "ALL");
                setPage(1);
              }}
              className="h-8.5 cursor-pointer rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 text-xs text-(--color-foreground)"
            >
              <option value="ALL">All risk</option>
              <option value="LOW">Low risk</option>
              <option value="MEDIUM">Medium risk</option>
              <option value="HIGH">High risk</option>
            </select>

            {canWrite && (
              <button
                type="button"
                onClick={() => setShowCreateModal(true)}
                className="inline-flex h-8.5 cursor-pointer items-center gap-1.5 rounded-sm bg-(--color-primary) px-3.5 text-xs font-semibold text-(--color-on-primary) transition hover:opacity-90"
              >
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                New supplier
              </button>
            )}
          </div>
        </div>

        {actionError && (
          <div
            role="alert"
            className="mx-5 mt-3 rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-3 py-2 text-xs text-(--color-danger-fg)"
          >
            {actionError}
          </div>
        )}

        <div className="min-w-0 flex-1 overflow-auto" aria-busy={suppliersQuery.isFetching}>
          {suppliersQuery.isLoading ? (
            <p className="p-6 text-sm text-(--color-muted-foreground)">Loading suppliers...</p>
          ) : suppliersQuery.isError ? (
            <div className="p-6 text-sm text-(--color-destructive)">
              Unable to load suppliers.
            </div>
          ) : items.length === 0 ? (
            <p className="p-6 text-sm text-(--color-muted-foreground)">No suppliers found.</p>
          ) : (
            <table
              className={`w-full min-w-[980px] table-fixed border-collapse text-left text-xs transition-opacity ${
                suppliersQuery.isPlaceholderData ? "opacity-60" : ""
              }`}
            >
              <thead className="sticky top-0 bg-(--color-surface-subtle) text-[11px] font-bold uppercase tracking-widest text-(--color-muted-foreground)">
                <tr className="border-b border-(--color-border)">
                  <th className="w-[72px] px-2.5 py-3">Code</th>
                  <th className="w-[190px] px-2.5 py-3">Name</th>
                  <th className="w-[83px] px-2.5 py-3">Country</th>
                  <th className="w-[98px] px-2.5 py-3">Category</th>
                  <th className="w-[84px] px-2.5 py-3">Status</th>
                  <th className="w-[70px] px-2.5 py-3">Risk</th>
                  <th className="w-[68px] px-2.5 py-3 text-right">Contracts</th>
                  <th className="w-[115px] px-2.5 py-3">ERP</th>
                  {canWrite && <th className="w-[200px] px-2.5 py-3 text-right">Actions</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-(--color-border)">
                {items.map((sup) => (
                  <tr
                    key={sup.id}
                    onClick={() => onOpenSupplier?.(sup.id)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") onOpenSupplier?.(sup.id);
                    }}
                    tabIndex={onOpenSupplier ? 0 : undefined}
                    className={`hover:bg-(--color-surface-subtle) ${onOpenSupplier ? "cursor-pointer focus-visible:outline-2 focus-visible:outline-(--color-ring)" : ""}`}
                  >
                    <td className="px-2.5 py-3 font-semibold text-(--color-foreground)">
                      {sup.supplier_code}
                    </td>
                    <td className="px-2.5 py-3 font-medium text-(--color-foreground)">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span>{sup.name}</span>
                        {sup.compliance_expired && (
                          <span className="inline-flex items-center gap-1 rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-1.5 py-0.5 text-[11px] font-semibold text-(--color-danger-fg)">
                            <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                            Compliance expired
                          </span>
                        )}
                      </div>
                      {sup.contact_email && (
                        <div className="text-[11px] text-(--color-muted-foreground)">
                          {sup.contact_email}
                        </div>
                      )}
                    </td>
                    <td className="px-2.5 py-3 text-(--color-muted-foreground)">
                      {getCountryName(sup.country)}
                    </td>
                    <td className="px-2.5 py-3 text-(--color-muted-foreground)">{sup.category}</td>
                    <td className="px-2.5 py-3">
                      <span
                        className={`inline-flex rounded-sm border px-2 py-0.5 text-[11px] font-semibold ${
                          sup.status === "ACTIVE"
                            ? "border-(--color-success-border) bg-(--color-success-bg) text-(--color-success-fg)"
                            : sup.status === "BLOCKED"
                              ? "border-(--color-danger-border) bg-(--color-danger-bg) text-(--color-danger-fg)"
                              : sup.status === "ONBOARDING"
                                ? "border-(--color-info-border) bg-(--color-info-bg) text-(--color-info-fg)"
                                : "border-(--color-border) bg-(--color-muted) text-(--color-muted-foreground)"
                        }`}
                      >
                        {sup.status}
                      </span>
                    </td>
                    <td className="px-2.5 py-3">
                      {sup.risk_rating ? (
                        <span
                          className={`inline-flex rounded-sm border px-2 py-0.5 text-[11px] font-semibold ${
                            sup.risk_rating === "HIGH"
                              ? "border-(--color-danger-border) bg-(--color-danger-bg) text-(--color-danger-fg)"
                              : sup.risk_rating === "MEDIUM"
                                ? "border-(--color-warning-border) bg-(--color-warning-bg) text-(--color-warning-fg)"
                                : "border-(--color-success-border) bg-(--color-success-bg) text-(--color-success-fg)"
                          }`}
                        >
                          {sup.risk_rating}
                        </span>
                      ) : (
                        <span className="text-(--color-muted-foreground)">—</span>
                      )}
                    </td>
                    <td className="px-2.5 py-3 text-right font-semibold text-(--color-foreground)">
                      {sup.visible_contract_count ?? 0}
                    </td>
                    <td className="px-2.5 py-3 text-[11px] text-(--color-muted-foreground)">
                      {sup.erp_reference || (
                        <span
                          className="inline-flex items-center rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) px-1.5 py-0.5 text-[10px] font-semibold text-(--color-warning-fg)"
                          title="Entered manually – not linked to the ERP supplier master"
                        >
                          Unverified
                        </span>
                      )}
                    </td>
                    {canWrite && (
                      <td
                        className="px-2.5 py-3 text-right"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <div className="inline-flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => setEditingSupplier(sup)}
                            className="inline-flex cursor-pointer items-center gap-1 rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 py-1 text-[11px] font-semibold text-(--color-foreground) hover:bg-(--color-surface-subtle)"
                          >
                            <Pencil className="h-3 w-3" aria-hidden="true" />
                            Edit
                          </button>
                          {(sup.status === "ACTIVE" || sup.status === "INACTIVE") && (
                            <button
                              type="button"
                              disabled={toggleStatusMutation.isPending}
                              onClick={() => toggleStatusMutation.mutate(sup)}
                              className="cursor-pointer rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 py-1 text-[11px] font-semibold text-(--color-muted-foreground) hover:bg-(--color-surface-subtle) hover:text-(--color-foreground)"
                            >
                              {sup.status === "ACTIVE" ? "Deactivate" : "Activate"}
                            </button>
                          )}
                        </div>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <PaginationBar
          page={page}
          pageSize={pageSize}
          total={total}
          itemLabel="suppliers"
          isFetching={suppliersQuery.isFetching}
          onPageChange={setPage}
          onPageSizeChange={(nextSize) => {
            setPageSize(nextSize);
            setPage(1);
          }}
        />
      </div>

      {showCreateModal && (
        <QuickSupplierModal
          onClose={() => setShowCreateModal(false)}
          onSaved={() => {
            setPage(1);
            setShowCreateModal(false);
          }}
        />
      )}

      {editingSupplier && (
        <QuickSupplierModal
          key={editingSupplier.id}
          supplier={editingSupplier}
          onClose={() => setEditingSupplier(null)}
          onSaved={() => setEditingSupplier(null)}
        />
      )}
    </div>
  );
}

import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { Building2, Pencil, Plus, Search } from "lucide-react";
import { useEffect, useState } from "react";
import {
  ApiError,
  fetchSuppliers,
  updateSupplier,
  withRequestConcurrency,
  type Supplier,
  type SupplierStatus,
} from "../../api";
import { isStaleVersionError } from "../../utils/concurrency";
import { getCountryName } from "../../utils/countries";
import { usePagedSearch } from "../../utils/useDebouncedValue";
import { PaginationBar } from "../common/PaginationBar";
import { QuickSupplierModal } from "./QuickSupplierModal";

interface SuppliersViewProps {
  canWrite: boolean;
}

export function SuppliersView({ canWrite }: SuppliersViewProps) {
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
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [editingSupplier, setEditingSupplier] = useState<Supplier | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const suppliersQuery = useQuery({
    queryKey: ["suppliers", debouncedSearch, statusFilter, page, pageSize],
    queryFn: () =>
      fetchSuppliers({
        q: debouncedSearch || undefined,
        status: statusFilter === "ALL" ? undefined : statusFilter,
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
      <div className="mx-auto flex min-h-0 w-full max-w-6xl flex-1 flex-col rounded-[var(--radius-md)] border border-[var(--color-border)] bg-[var(--color-card)]">
        <div className="flex flex-wrap items-center gap-3 border-b border-[var(--color-border)] px-5 py-4">
          <div className="flex items-center gap-2.5">
            <Building2 className="h-5 w-5 text-[var(--color-primary)]" aria-hidden="true" />
            <div>
              <h1 className="text-lg font-bold tracking-tight text-[var(--color-foreground)]">
                Suppliers
              </h1>
              <p className="text-xs text-[var(--color-muted-foreground)]">
                Registered supplier records linked to contracts
              </p>
            </div>
          </div>

          <div className="ml-auto flex flex-wrap items-center gap-2.5">
            <div className="relative">
              <Search
                className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[var(--color-muted-foreground)]"
                aria-hidden="true"
              />
              <input
                type="search"
                aria-label="Search suppliers"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search name or SUP code"
                className="h-8.5 rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-card)] pl-8 pr-3 text-xs text-[var(--color-foreground)] placeholder:text-[var(--color-muted-foreground)] focus:border-[var(--color-ring)] focus:outline-2 focus:outline-[var(--color-ring)]"
              />
            </div>

            <select
              aria-label="Filter supplier status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value as SupplierStatus | "ALL");
                setPage(1);
              }}
              className="h-8.5 cursor-pointer rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-card)] px-2.5 text-xs text-[var(--color-foreground)]"
            >
              <option value="ALL">All statuses</option>
              <option value="ACTIVE">Active</option>
              <option value="INACTIVE">Inactive</option>
            </select>

            {canWrite && (
              <button
                type="button"
                onClick={() => setShowCreateModal(true)}
                className="inline-flex h-8.5 cursor-pointer items-center gap-1.5 rounded-[var(--radius-sm)] bg-[var(--color-primary)] px-3.5 text-xs font-semibold text-[var(--color-on-primary)] transition hover:opacity-90"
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
            className="mx-5 mt-3 rounded-[var(--radius-sm)] border border-[var(--color-danger-border)] bg-[var(--color-danger-bg)] px-3 py-2 text-xs text-[var(--color-danger-fg)]"
          >
            {actionError}
          </div>
        )}

        <div className="flex-1 overflow-auto" aria-busy={suppliersQuery.isFetching}>
          {suppliersQuery.isLoading ? (
            <p className="p-6 text-sm text-[var(--color-muted-foreground)]">Loading suppliers...</p>
          ) : suppliersQuery.isError ? (
            <div className="p-6 text-sm text-[var(--color-destructive)]">
              Unable to load suppliers.
            </div>
          ) : items.length === 0 ? (
            <p className="p-6 text-sm text-[var(--color-muted-foreground)]">No suppliers found.</p>
          ) : (
            <table
              className={`w-full border-collapse text-left text-xs transition-opacity ${
                suppliersQuery.isPlaceholderData ? "opacity-60" : ""
              }`}
            >
              <thead className="sticky top-0 bg-[var(--color-surface-subtle)] text-[11px] font-bold uppercase tracking-widest text-[var(--color-muted-foreground)]">
                <tr className="border-b border-[var(--color-border)]">
                  <th className="px-4 py-3">Code</th>
                  <th className="px-4 py-3">Name</th>
                  <th className="px-4 py-3">Country</th>
                  <th className="px-4 py-3">Category</th>
                  <th className="px-4 py-3">ERP Ref</th>
                  <th className="px-4 py-3">Status</th>
                  {canWrite && <th className="px-4 py-3 text-right">Actions</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--color-border)]">
                {items.map((sup) => (
                  <tr key={sup.id} className="hover:bg-[var(--color-surface-subtle)]">
                    <td className="px-4 py-3 font-semibold text-[var(--color-foreground)]">
                      {sup.supplier_code}
                    </td>
                    <td className="px-4 py-3 font-medium text-[var(--color-foreground)]">
                      <div>{sup.name}</div>
                      {sup.contact_email && (
                        <div className="text-[11px] text-[var(--color-muted-foreground)]">
                          {sup.contact_email}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3 text-[var(--color-muted-foreground)]">
                      {getCountryName(sup.country)}
                    </td>
                    <td className="px-4 py-3 text-[var(--color-muted-foreground)]">{sup.category}</td>
                    <td className="px-4 py-3 text-[var(--color-muted-foreground)]">
                      {sup.erp_reference || "–"}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-flex rounded-[var(--radius-sm)] border px-2 py-0.5 text-[11px] font-semibold ${
                          sup.status === "ACTIVE"
                            ? "border-[var(--color-success-border)] bg-[var(--color-success-bg)] text-[var(--color-success-fg)]"
                            : "border-[var(--color-border)] bg-[var(--color-muted)] text-[var(--color-muted-foreground)]"
                        }`}
                      >
                        {sup.status}
                      </span>
                    </td>
                    {canWrite && (
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => setEditingSupplier(sup)}
                            className="inline-flex cursor-pointer items-center gap-1 rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-card)] px-2.5 py-1 text-[11px] font-semibold text-[var(--color-foreground)] hover:bg-[var(--color-surface-subtle)]"
                          >
                            <Pencil className="h-3 w-3" aria-hidden="true" />
                            Edit
                          </button>
                          <button
                            type="button"
                            disabled={toggleStatusMutation.isPending}
                            onClick={() => toggleStatusMutation.mutate(sup)}
                            className="cursor-pointer rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-card)] px-2.5 py-1 text-[11px] font-semibold text-[var(--color-muted-foreground)] hover:bg-[var(--color-surface-subtle)] hover:text-[var(--color-foreground)]"
                          >
                            {sup.status === "ACTIVE" ? "Deactivate" : "Activate"}
                          </button>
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

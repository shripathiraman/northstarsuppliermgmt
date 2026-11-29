import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { Pencil, Plus, Search, Users } from "lucide-react";
import { useEffect, useState } from "react";
import {
  ApiError,
  fetchAdminUsers,
  updateAdminUser,
  withRequestConcurrency,
  type AdminUser,
  type UserRole,
} from "../../api";
import { isStaleVersionError } from "../../utils/concurrency";
import { formatUserRole } from "../../utils/format";
import { usePagedSearch } from "../../utils/useDebouncedValue";
import { PaginationBar } from "../common/PaginationBar";
import { USER_ROLE_OPTIONS, UserModal } from "./UserModal";

interface UsersViewProps {
  currentUserId: string;
}

export function UsersView({ currentUserId }: UsersViewProps) {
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
  const [roleFilter, setRoleFilter] = useState<UserRole | "ALL">("ALL");
  const [statusFilter, setStatusFilter] = useState<"ALL" | "ACTIVE" | "INACTIVE">(
    "ALL",
  );
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [editingUser, setEditingUser] = useState<AdminUser | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const activeParam =
    statusFilter === "ALL" ? undefined : statusFilter === "ACTIVE";

  const usersQuery = useQuery({
    queryKey: [
      "admin-users",
      debouncedSearch,
      roleFilter,
      statusFilter,
      page,
      pageSize,
    ],
    queryFn: () =>
      fetchAdminUsers({
        q: debouncedSearch || undefined,
        role: roleFilter === "ALL" ? undefined : roleFilter,
        active: activeParam,
        page,
        size: pageSize,
      }),
    placeholderData: keepPreviousData,
  });

  const toggleActiveMutation = useMutation({
    mutationFn: (target: AdminUser) =>
      withRequestConcurrency({ ifMatch: target.version }, () =>
        updateAdminUser(target.id, { active: !target.active }),
      ),
    onMutate: () => {
      setActionError(null);
    },
    onSuccess: () => {
      void Promise.all([
        queryClient.invalidateQueries({ queryKey: ["admin-users"] }),
        queryClient.invalidateQueries({ queryKey: ["users"] }),
      ]);
    },
    onError: (err: unknown) => {
      if (isStaleVersionError(err)) {
        void queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      }
      if (err instanceof ApiError) {
        setActionError(err.message);
      } else {
        setActionError("Unable to update user status. Please try again.");
      }
    },
  });

  const items = usersQuery.data?.items ?? [];
  const total = usersQuery.data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  useEffect(() => {
    if (
      usersQuery.data &&
      !usersQuery.isPlaceholderData &&
      total > 0 &&
      page > totalPages
    ) {
      setPage(totalPages);
    }
  }, [
    usersQuery.data,
    usersQuery.isPlaceholderData,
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
            <Users className="h-5 w-5 text-[var(--color-primary)]" aria-hidden="true" />
            <div>
              <h1 className="text-lg font-bold tracking-tight text-[var(--color-foreground)]">
                Users
              </h1>
              <p className="text-xs text-[var(--color-muted-foreground)]">
                Manage internal user accounts, roles, and access status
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
                aria-label="Search users"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search name, email, or department"
                className="h-8.5 w-56 rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-card)] pl-8 pr-3 text-xs text-[var(--color-foreground)] placeholder:text-[var(--color-muted-foreground)] focus:border-[var(--color-ring)] focus:outline-2 focus:outline-[var(--color-ring)]"
              />
            </div>

            <select
              aria-label="Filter user role"
              value={roleFilter}
              onChange={(e) => {
                setRoleFilter(e.target.value as UserRole | "ALL");
                setPage(1);
              }}
              className="h-8.5 cursor-pointer rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-card)] px-2.5 text-xs text-[var(--color-foreground)]"
            >
              <option value="ALL">All roles</option>
              {USER_ROLE_OPTIONS.map((opt) => (
                <option key={opt} value={opt}>
                  {formatUserRole(opt)}
                </option>
              ))}
            </select>

            <select
              aria-label="Filter user status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(
                  e.target.value as "ALL" | "ACTIVE" | "INACTIVE",
                );
                setPage(1);
              }}
              className="h-8.5 cursor-pointer rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-card)] px-2.5 text-xs text-[var(--color-foreground)]"
            >
              <option value="ALL">All statuses</option>
              <option value="ACTIVE">Active</option>
              <option value="INACTIVE">Inactive</option>
            </select>

            <button
              type="button"
              onClick={() => setShowCreateModal(true)}
              className="inline-flex h-8.5 cursor-pointer items-center gap-1.5 rounded-[var(--radius-sm)] bg-[var(--color-primary)] px-3.5 text-xs font-semibold text-[var(--color-on-primary)] transition hover:opacity-90"
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              New user
            </button>
          </div>
        </div>

        {actionError && (
          <div
            role="alert"
            className="mx-5 mt-3 rounded-[var(--radius-sm)] border border-[var(--color-danger-border)] bg-[var(--color-danger-bg)] px-3.5 py-2 text-xs font-medium text-[var(--color-danger-fg)]"
          >
            {actionError}
          </div>
        )}

        <div className="flex-1 overflow-auto" aria-busy={usersQuery.isFetching}>
          {usersQuery.isLoading ? (
            <p className="p-6 text-sm text-[var(--color-muted-foreground)]">Loading users...</p>
          ) : usersQuery.isError ? (
            <div className="p-6 text-sm text-[var(--color-destructive)]">
              Unable to load users.
            </div>
          ) : items.length === 0 ? (
            <p className="p-6 text-sm text-[var(--color-muted-foreground)]">No users found.</p>
          ) : (
            <table
              className={`w-full border-collapse text-left text-xs transition-opacity ${
                usersQuery.isPlaceholderData ? "opacity-60" : ""
              }`}
            >
              <thead className="sticky top-0 bg-[var(--color-surface-subtle)] text-[11px] font-bold uppercase tracking-widest text-[var(--color-muted-foreground)]">
                <tr className="border-b border-[var(--color-border)]">
                  <th className="px-4 py-3">Name</th>
                  <th className="px-4 py-3">Email</th>
                  <th className="px-4 py-3">Role</th>
                  <th className="px-4 py-3">Department</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--color-border)]">
                {items.map((u) => {
                  const isSelf = u.id === currentUserId;
                  return (
                    <tr key={u.id} className="hover:bg-[var(--color-surface-subtle)]">
                      <td className="px-4 py-3 font-semibold text-[var(--color-foreground)]">
                        <span>{u.full_name}</span>
                        {isSelf && (
                          <span className="ml-2 rounded-[var(--radius-sm)] border border-[var(--color-info-border)] bg-[var(--color-info-bg)] px-2 py-0.5 text-[10px] font-semibold text-[var(--color-info-fg)]">
                            You
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-[var(--color-muted-foreground)]">{u.email}</td>
                      <td className="px-4 py-3">
                        <span className="inline-flex rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface-subtle)] px-2 py-0.5 text-[11px] font-medium text-[var(--color-foreground)]">
                          {formatUserRole(u.role)}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-[var(--color-muted-foreground)]">
                        {u.department || "–"}
                      </td>
                      <td className="px-4 py-3">
                        <span
                          className={`inline-flex rounded-[var(--radius-sm)] border px-2 py-0.5 text-[11px] font-semibold ${
                            u.active
                              ? "border-[var(--color-success-border)] bg-[var(--color-success-bg)] text-[var(--color-success-fg)]"
                              : "border-[var(--color-border)] bg-[var(--color-muted)] text-[var(--color-muted-foreground)]"
                          }`}
                        >
                          {u.active ? "ACTIVE" : "INACTIVE"}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => setEditingUser(u)}
                            className="inline-flex cursor-pointer items-center gap-1 rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-card)] px-2.5 py-1 text-[11px] font-semibold text-[var(--color-foreground)] hover:bg-[var(--color-surface-subtle)]"
                          >
                            <Pencil className="h-3 w-3" aria-hidden="true" />
                            Edit
                          </button>
                          <button
                            type="button"
                            disabled={isSelf || toggleActiveMutation.isPending}
                            title={
                              isSelf
                                ? "You cannot deactivate your own account"
                                : undefined
                            }
                            onClick={() => toggleActiveMutation.mutate(u)}
                            className="cursor-pointer rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-card)] px-2.5 py-1 text-[11px] font-semibold text-[var(--color-muted-foreground)] hover:bg-[var(--color-surface-subtle)] hover:text-[var(--color-foreground)] disabled:cursor-not-allowed disabled:opacity-50"
                          >
                            {u.active ? "Deactivate" : "Activate"}
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>

        <PaginationBar
          page={page}
          pageSize={pageSize}
          total={total}
          itemLabel="users"
          isFetching={usersQuery.isFetching}
          onPageChange={setPage}
          onPageSizeChange={(nextSize) => {
            setPageSize(nextSize);
            setPage(1);
          }}
        />
      </div>

      {showCreateModal && (
        <UserModal
          currentUserId={currentUserId}
          onClose={() => setShowCreateModal(false)}
          onSaved={() => {
            setPage(1);
            setShowCreateModal(false);
          }}
        />
      )}

      {editingUser && (
        <UserModal
          key={editingUser.id}
          user={editingUser}
          currentUserId={currentUserId}
          onClose={() => setEditingUser(null)}
          onSaved={() => setEditingUser(null)}
        />
      )}
    </div>
  );
}

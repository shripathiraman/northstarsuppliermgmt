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
    <div className="flex min-h-0 flex-1 flex-col p-6">
      <div className="mx-auto flex min-h-0 w-full max-w-6xl flex-1 flex-col rounded-xl border border-[#e4e7ec] bg-white">
        <div className="flex flex-wrap items-center gap-3 border-b border-[#e4e7ec] px-5 py-4">
          <div className="flex items-center gap-2.5">
            <Users className="h-5 w-5 text-[#14213d]" aria-hidden="true" />
            <div>
              <h1 className="text-lg font-bold text-[#1c2333]">Users</h1>
              <p className="text-xs text-[#667085]">
                Manage internal user accounts, roles, and access status
              </p>
            </div>
          </div>

          <div className="ml-auto flex flex-wrap items-center gap-2.5">
            <div className="relative">
              <Search
                className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[#667085]"
                aria-hidden="true"
              />
              <input
                type="search"
                aria-label="Search users"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search name, email, or department"
                className="h-8.5 w-56 rounded-lg border border-[#d0d5dd] pl-8 pr-3 text-xs focus:border-[#1d4ed8] focus:outline-2 focus:outline-[#1d4ed8]/25"
              />
            </div>

            <select
              aria-label="Filter user role"
              value={roleFilter}
              onChange={(e) => {
                setRoleFilter(e.target.value as UserRole | "ALL");
                setPage(1);
              }}
              className="h-8.5 rounded-lg border border-[#d0d5dd] bg-white px-2.5 text-xs text-[#1c2333]"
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
              className="h-8.5 rounded-lg border border-[#d0d5dd] bg-white px-2.5 text-xs text-[#1c2333]"
            >
              <option value="ALL">All statuses</option>
              <option value="ACTIVE">Active</option>
              <option value="INACTIVE">Inactive</option>
            </select>

            <button
              type="button"
              onClick={() => setShowCreateModal(true)}
              className="inline-flex h-8.5 items-center gap-1.5 rounded-lg bg-[#14213d] px-3.5 text-xs font-semibold text-white hover:bg-[#1f2f52]"
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              New user
            </button>
          </div>
        </div>

        {actionError && (
          <div
            role="alert"
            className="mx-5 mt-3 rounded-lg bg-[#fdecea] px-3.5 py-2 text-xs font-medium text-[#b42318]"
          >
            {actionError}
          </div>
        )}

        <div className="flex-1 overflow-auto" aria-busy={usersQuery.isFetching}>
          {usersQuery.isLoading ? (
            <p className="p-6 text-sm text-[#667085]">Loading users...</p>
          ) : usersQuery.isError ? (
            <div className="p-6 text-sm text-[#b42318]">
              Unable to load users.
            </div>
          ) : items.length === 0 ? (
            <p className="p-6 text-sm text-[#667085]">No users found.</p>
          ) : (
            <table
              className={`w-full border-collapse text-left text-xs transition-opacity ${
                usersQuery.isPlaceholderData ? "opacity-60" : ""
              }`}
            >
              <thead className="sticky top-0 bg-[#fafbfc] text-[11px] font-bold uppercase tracking-wider text-[#667085]">
                <tr className="border-b border-[#e4e7ec]">
                  <th className="px-4 py-3">Name</th>
                  <th className="px-4 py-3">Email</th>
                  <th className="px-4 py-3">Role</th>
                  <th className="px-4 py-3">Department</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#e4e7ec]">
                {items.map((u) => {
                  const isSelf = u.id === currentUserId;
                  return (
                    <tr key={u.id} className="hover:bg-slate-50/70">
                      <td className="px-4 py-3 font-semibold text-[#1c2333]">
                        <span>{u.full_name}</span>
                        {isSelf && (
                          <span className="ml-2 rounded-full bg-[#f0f5ff] px-2 py-0.5 text-[10px] font-semibold text-[#1d4ed8]">
                            You
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-[#475467]">{u.email}</td>
                      <td className="px-4 py-3">
                        <span className="inline-flex rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-[#1c2333]">
                          {formatUserRole(u.role)}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-[#475467]">
                        {u.department || "–"}
                      </td>
                      <td className="px-4 py-3">
                        <span
                          className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                            u.active
                              ? "bg-[#e6f4ee] text-[#0b6e4f]"
                              : "bg-[#eef0f3] text-[#475467]"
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
                            className="inline-flex items-center gap-1 rounded-md border border-[#e4e7ec] bg-white px-2.5 py-1 text-[11px] font-semibold text-[#1c2333] hover:bg-slate-50"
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
                            className="rounded-md border border-[#e4e7ec] bg-white px-2.5 py-1 text-[11px] font-semibold text-[#475467] hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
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

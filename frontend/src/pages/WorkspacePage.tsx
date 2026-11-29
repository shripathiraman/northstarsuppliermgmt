import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import {
  ApiError,
  fetchContractActivity,
  fetchContractDetail,
  fetchContracts,
  fetchWorkspaceSummary,
  type BucketFilter,
  type ContractListItem,
  type UserSummary,
} from "../api";
import { ActivityFeed } from "../components/contracts/ActivityFeed";
import { ApprovalsPanel } from "../components/contracts/ApprovalsPanel";
import { ContractDetail } from "../components/contracts/ContractDetail";
import { ContractList } from "../components/contracts/ContractList";
import { CreateContractWizard } from "../components/contracts/CreateContractWizard";
import { DocumentViewer } from "../components/contracts/DocumentViewer";
import { ProfileMenu } from "../components/layout/ProfileMenu";
import { SearchBar } from "../components/common/SearchBar";
import { Sidebar, type WorkspaceView } from "../components/layout/Sidebar";
import { StatusTiles } from "../components/common/StatusTiles";
import { SuppliersView } from "../components/suppliers/SuppliersView";
import { UsersView } from "../components/users/UsersView";
import {
  normalizePathname,
  resolveViewFromPath,
  VIEW_PATHS,
} from "../utils/navigation";

interface WorkspacePageProps {
  user: UserSummary;
  onSignOut: () => void;
}

const PAGE_SIZE = 25;

export function WorkspacePage({ user, onSignOut }: WorkspacePageProps) {
  const canWrite = user.role === "PROCUREMENT" || user.role === "ADMIN";
  const isAdmin = user.role === "ADMIN";

  const [activeView, setActiveView] = useState<WorkspaceView>(
    () =>
      resolveViewFromPath(window.location.pathname, { canWrite, isAdmin }).view,
  );
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);

  useEffect(() => {
    const syncFromLocation = () => {
      const { view, canonicalPath } = resolveViewFromPath(
        window.location.pathname,
        { canWrite, isAdmin },
      );
      setActiveView(view);
      if (normalizePathname(window.location.pathname) !== canonicalPath) {
        window.history.replaceState({ view }, "", canonicalPath);
      }
    };

    syncFromLocation();
    window.addEventListener("popstate", syncFromLocation);
    return () => window.removeEventListener("popstate", syncFromLocation);
  }, [canWrite, isAdmin]);

  function handleSelectView(nextView: WorkspaceView) {
    const { view, canonicalPath } = resolveViewFromPath(
      VIEW_PATHS[nextView],
      { canWrite, isAdmin },
    );
    setActiveView(view);
    if (normalizePathname(window.location.pathname) !== canonicalPath) {
      window.history.pushState({ view }, "", canonicalPath);
    }
  }

  const [searchInput, setSearchInput] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [activeBucket, setActiveBucket] = useState<BucketFilter | null>(null);
  const [page, setPage] = useState(1);
  const [extraPages, setExtraPages] = useState<ContractListItem[]>([]);
  const [selectedContractId, setSelectedContractId] = useState<string | null>(
    null,
  );
  const [viewerVersionId, setViewerVersionId] = useState<string | null>(null);

  // 300 ms search debounce
  useEffect(() => {
    const timer = setTimeout(() => {
      const trimmed = searchInput.trim();
      const next = trimmed.length >= 2 ? trimmed : "";
      setDebouncedQuery((prev) => {
        if (prev !== next) {
          setPage(1);
          setExtraPages([]);
        }
        return next;
      });
    }, 300);
    return () => clearTimeout(timer);
  }, [searchInput]);

  const summaryQuery = useQuery({
    queryKey: ["workspace-summary", user.id],
    queryFn: fetchWorkspaceSummary,
  });

  const listQuery = useQuery({
    queryKey: ["contracts", user.id, activeBucket, debouncedQuery, page],
    queryFn: () =>
      fetchContracts({
        bucket: activeBucket,
        q: debouncedQuery || undefined,
        page,
        size: PAGE_SIZE,
      }),
    placeholderData: keepPreviousData,
  });

  useEffect(() => {
    if (page > 1 && listQuery.data && !listQuery.isPlaceholderData) {
      setExtraPages((prev) => {
        const existing = new Set(prev.map((p) => p.id));
        const additions = listQuery.data.items.filter(
          (item) => !existing.has(item.id),
        );
        return additions.length > 0 ? [...prev, ...additions] : prev;
      });
    }
  }, [page, listQuery.data, listQuery.isPlaceholderData]);

  const firstPageItems = useMemo(() => {
    if (page === 1) return listQuery.data?.items ?? [];
    return extraPages;
  }, [page, listQuery.data, extraPages]);

  const totalContracts = listQuery.data?.total ?? 0;

  // Auto-select first row when list loads or current selection leaves list (AC-3.2)
  useEffect(() => {
    if (listQuery.isFetching) return;
    if (firstPageItems.length === 0) {
      setSelectedContractId(null);
      return;
    }
    const stillVisible = firstPageItems.some(
      (item) => item.id === selectedContractId,
    );
    if (!stillVisible) {
      setSelectedContractId(firstPageItems[0].id);
    }
  }, [firstPageItems, selectedContractId, listQuery.isFetching]);

  const detailQuery = useQuery({
    queryKey: ["contract-detail", selectedContractId],
    queryFn: () => {
      if (!selectedContractId) {
        throw new Error("No contract selected");
      }
      return fetchContractDetail(selectedContractId);
    },
    enabled: selectedContractId !== null,
  });

  const activityQuery = useQuery({
    queryKey: ["contract-activity", selectedContractId],
    queryFn: () => {
      if (!selectedContractId) {
        throw new Error("No contract selected");
      }
      return fetchContractActivity(selectedContractId, 10);
    },
    enabled: selectedContractId !== null,
  });

  function handleToggleBucket(bucket: BucketFilter) {
    setPage(1);
    setExtraPages([]);
    setActiveBucket((prev) => (prev === bucket ? null : bucket));
  }

  function handleClearSearch() {
    setSearchInput("");
    setDebouncedQuery("");
    setPage(1);
    setExtraPages([]);
  }

  function handleLoadMore() {
    if (page === 1 && listQuery.data) {
      setExtraPages(listQuery.data.items);
    }
    setPage((p) => p + 1);
  }

  function handleContractCreated(contractId: string) {
    setActiveBucket(null);
    setSearchInput("");
    setDebouncedQuery("");
    setPage(1);
    setExtraPages([]);
    setSelectedContractId(contractId);
    handleSelectView("workspace");
  }

  const isDetailNotFound =
    detailQuery.isError &&
    detailQuery.error instanceof ApiError &&
    detailQuery.error.status === 404;

  return (
    <div className="flex h-screen flex-col bg-[var(--color-background)] text-[var(--color-foreground)]">
      {/* Header */}
      <header className="grid h-15 shrink-0 grid-cols-[minmax(max-content,1fr)_minmax(0,36rem)_minmax(max-content,1fr)] items-center gap-4 border-b border-[var(--color-border)] bg-[var(--color-card)] px-4 text-[var(--color-foreground)] sm:px-6">
        <div className="flex items-center gap-2.5 justify-self-start text-sm font-bold tracking-tight sm:text-base">
          <span className="grid h-6.5 w-6.5 place-items-center rounded-[var(--radius-sm)] bg-[var(--color-primary)] text-xs text-[var(--color-on-primary)]">
            ✦
          </span>
          <span>Northstar Contracts</span>
        </div>

        <div className="flex w-full justify-center">
          {activeView === "workspace" && (
            <SearchBar
              value={searchInput}
              onChange={setSearchInput}
              onClear={handleClearSearch}
            />
          )}
        </div>

        <div className="justify-self-end">
          <ProfileMenu user={user} onSignOut={onSignOut} />
        </div>
      </header>

      {/* Body: Collapsible Left Sidebar + Active View */}
      <div className="flex min-h-0 flex-1">
        <Sidebar
          activeView={activeView}
          canWrite={canWrite}
          isAdmin={isAdmin}
          collapsed={sidebarCollapsed}
          onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
          onSelectView={handleSelectView}
        />

        {activeView === "create-contract" && canWrite ? (
          <CreateContractWizard
            onCancel={() => handleSelectView("workspace")}
            onComplete={handleContractCreated}
            canSetConfidential={canWrite}
          />
        ) : activeView === "suppliers" ? (
          <SuppliersView canWrite={canWrite} />
        ) : activeView === "users" && isAdmin ? (
          <UsersView currentUserId={user.id} />
        ) : (
          <div className="flex min-h-0 flex-1 flex-col">
            <StatusTiles
              summary={summaryQuery.data}
              isLoading={summaryQuery.isLoading}
              isError={summaryQuery.isError}
              activeBucket={activeBucket}
              onToggleBucket={handleToggleBucket}
              onRetry={() => void summaryQuery.refetch()}
            />

            <main className="grid min-h-0 flex-1 grid-cols-1 gap-4 overflow-y-auto px-4 py-4 sm:px-6 lg:grid-cols-[340px_1fr_340px] lg:overflow-hidden">
              <ContractList
                items={firstPageItems}
                total={totalContracts}
                selectedId={selectedContractId}
                activeSearch={searchInput}
                activeBucket={activeBucket}
                isLoading={listQuery.isLoading && page === 1}
                isError={listQuery.isError}
                isLoadingMore={listQuery.isFetching && page > 1}
                onSelect={setSelectedContractId}
                onLoadMore={handleLoadMore}
                onClearSearch={handleClearSearch}
                onRetry={() => void listQuery.refetch()}
              />

              <ContractDetail
                contract={detailQuery.data}
                isLoading={selectedContractId !== null && detailQuery.isLoading}
                isError={detailQuery.isError}
                isNotFound={isDetailNotFound}
                hasAnyContracts={firstPageItems.length > 0}
                onViewSource={(versionId) => setViewerVersionId(versionId)}
              />

              <aside
                aria-label="Approvals and activity"
                className="grid min-h-0 grid-rows-2 gap-4"
              >
                <ApprovalsPanel
                  approvals={detailQuery.data?.approvals}
                  isLoading={selectedContractId !== null && detailQuery.isLoading}
                />
                <ActivityFeed
                  events={activityQuery.data}
                  isLoading={
                    selectedContractId !== null && activityQuery.isLoading
                  }
                />
              </aside>
            </main>
          </div>
        )}
      </div>

      {/* View Source Document Modal (S4) */}
      {viewerVersionId && detailQuery.data && (
        <DocumentViewer
          contractId={detailQuery.data.id}
          contractTitle={detailQuery.data.title}
          contractRef={detailQuery.data.contract_ref}
          currentVersionId={detailQuery.data.current_version?.id ?? null}
          initialVersionId={viewerVersionId}
          onClose={() => setViewerVersionId(null)}
        />
      )}
    </div>
  );
}

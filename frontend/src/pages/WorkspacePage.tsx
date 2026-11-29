import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import {
  ApiError,
  fetchContractActivity,
  fetchContractDetail,
  fetchContractRenewals,
  fetchContracts,
  fetchDueRenewals,
  fetchWorkspaceSummary,
  submitContractForReview,
  type BucketFilter,
  type ContractDetail as ContractDetailModel,
  type ContractListItem,
  type RenewalCase,
  type UserSummary,
} from "../api";
import { ActivityFeed } from "../components/contracts/ActivityFeed";
import { ApprovalsPanel } from "../components/contracts/ApprovalsPanel";
import { ContractDetail } from "../components/contracts/ContractDetail";
import { ContractList } from "../components/contracts/ContractList";
import { CreateContractWizard } from "../components/contracts/CreateContractWizard";
import { DocumentViewer } from "../components/contracts/DocumentViewer";
import { EditContractModal } from "../components/contracts/EditContractModal";
import { ManageApproversModal } from "../components/contracts/ManageApproversModal";
import {
  AssignRenewalReviewersModal,
  FinalDecisionModal,
  NoticeProofModal,
  RecommendationModal,
  ResubmitRenewalModal,
  StartRenewalModal,
} from "../components/contracts/RenewalDialogs";
import { RenewalSection } from "../components/contracts/RenewalSection";
import { ReviewPanelModal } from "../components/contracts/ReviewPanelModal";
import { UploadVersionModal } from "../components/contracts/UploadVersionModal";
import { NotificationBell } from "../components/layout/NotificationBell";
import { ProfileMenu } from "../components/layout/ProfileMenu";
import { SearchBar } from "../components/common/SearchBar";
import { Sidebar, type WorkspaceView } from "../components/layout/Sidebar";
import { StatusTiles } from "../components/common/StatusTiles";
import { SuppliersView } from "../components/suppliers/SuppliersView";
import { UsersView } from "../components/users/UsersView";
import { EmailLogPage } from "./EmailLogPage";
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
  const [maintenanceDialog, setMaintenanceDialog] = useState<
    | "edit"
    | "upload"
    | "approvers"
    | "review"
    | "start-renewal"
    | "assign-reviewers"
    | "resubmit-renewal"
    | "recommend"
    | "decide-renewal"
    | "record-notice"
    | null
  >(null);
  const [submittingForReview, setSubmittingForReview] = useState(false);
  const queryClient = useQueryClient();
  const [resumeContract, setResumeContract] = useState<ContractDetailModel | null>(null);

  async function refreshAfterContractChange() {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["contract-detail"] }),
      queryClient.invalidateQueries({ queryKey: ["contract-renewals"] }),
      queryClient.invalidateQueries({ queryKey: ["due-renewals"] }),
      queryClient.invalidateQueries({ queryKey: ["contracts"] }),
      queryClient.invalidateQueries({ queryKey: ["workspace-summary"] }),
      queryClient.invalidateQueries({ queryKey: ["contract-activity"] }),
      queryClient.invalidateQueries({ queryKey: ["contract-versions"] }),
    ]);
  }

  function closeMaintenanceDialog() {
    setMaintenanceDialog(null);
  }

  async function handleContractMaintained() {
    setMaintenanceDialog(null);
    await refreshAfterContractChange();
  }

  const dueRenewalsQuery = useQuery({
    queryKey: ["due-renewals"],
    queryFn: () => fetchDueRenewals(365),
    retry: false,
  });

  const openRenewalContractIds = useMemo(() => {
    const ids = new Set<string>();
    for (const item of dueRenewalsQuery.data ?? []) {
      if (item.renewal_state === "open") {
        ids.add(item.contract_id);
      }
    }
    return ids;
  }, [dueRenewalsQuery.data]);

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

  const renewalsQuery = useQuery({
    queryKey: ["contract-renewals", selectedContractId],
    queryFn: () => {
      if (!selectedContractId) return Promise.resolve([] as RenewalCase[]);
      return fetchContractRenewals(selectedContractId);
    },
    enabled: selectedContractId !== null && detailQuery.isSuccess,
    retry: false,
  });

  const activeRenewalCase = useMemo(
    () =>
      renewalsQuery.data?.find(
        (c) => c.status === "OPEN" || c.status === "IN_REVIEW",
      ) ?? renewalsQuery.data?.[0],
    [renewalsQuery.data],
  );

  const pendingApproval = useMemo(
    () =>
      detailQuery.data?.status === "IN_REVIEW"
        ? detailQuery.data.approvals.find(
            (a) =>
              a.approver.id === user.id &&
              (a.status === "PENDING" || a.status === "IN_REVIEW"),
          )
        : undefined,
    [detailQuery.data?.approvals, detailQuery.data?.status, user.id],
  );

  const pendingRenewalReview = useMemo(
    () =>
      activeRenewalCase?.status === "IN_REVIEW"
        ? activeRenewalCase.reviews.find(
            (r) =>
              r.reviewer_user_id === user.id &&
              (r.status === "PENDING" || r.status === "IN_REVIEW"),
          )
        : undefined,
    [activeRenewalCase, user.id],
  );

  const canReviewRole = user.role !== "BUSINESS_OWNER";
  const hasPendingReview = Boolean(pendingApproval || pendingRenewalReview);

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

  // AC-12.7: one-click link from a notification. Filtering the list to the contract
  // reference keeps the selection stable even when the contract is not on page 1.
  function handleOpenContractFromNotification(contractId: string, contractRef: string | null) {
    setActiveBucket(null);
    setPage(1);
    setExtraPages([]);
    if (contractRef) {
      setSearchInput(contractRef);
      setDebouncedQuery(contractRef);
    }
    setSelectedContractId(contractId);
    handleSelectView("workspace");
  }

  const isDetailNotFound =
    detailQuery.isError &&
    detailQuery.error instanceof ApiError &&
    detailQuery.error.status === 404;

  return (
    <div className="flex h-screen flex-col bg-(--color-background) text-(--color-foreground)">
      {/* Header */}
      <header className="grid h-15 shrink-0 grid-cols-[minmax(max-content,1fr)_minmax(0,36rem)_minmax(max-content,1fr)] items-center gap-4 border-b border-(--color-border) bg-(--color-card) px-4 text-(--color-foreground) sm:px-6">
        <div className="flex items-center gap-2.5 justify-self-start text-sm font-bold tracking-tight sm:text-base">
          <span className="grid h-6.5 w-6.5 place-items-center rounded-sm bg-(--color-primary) text-xs text-(--color-on-primary)">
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

        <div className="flex items-center gap-2 justify-self-end">
          <NotificationBell
            userId={user.id}
            onOpenContract={handleOpenContractFromNotification}
            onOpenEmailLog={() => handleSelectView("email-log")}
          />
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
            key={resumeContract?.id ?? "new"}
            onCancel={() => {
              setResumeContract(null);
              handleSelectView("workspace");
            }}
            onComplete={(id) => {
              setResumeContract(null);
              void refreshAfterContractChange();
              handleContractCreated(id);
            }}
            canSetConfidential={canWrite}
            resumeContract={resumeContract}
          />
        ) : activeView === "suppliers" ? (
          <SuppliersView canWrite={canWrite} />
        ) : activeView === "email-log" ? (
          <EmailLogPage isAdmin={isAdmin} canRunReminders={canWrite} />
        ) : activeView === "users" && isAdmin ? (
          <UsersView currentUserId={user.id} />
        ) : (
          <div className="flex min-h-0 min-w-0 flex-1 flex-col">
            <StatusTiles
              summary={summaryQuery.data}
              isLoading={summaryQuery.isLoading}
              isError={summaryQuery.isError}
              activeBucket={activeBucket}
              onToggleBucket={handleToggleBucket}
              onRetry={() => void summaryQuery.refetch()}
            />

            <main className="grid min-h-0 flex-1 grid-cols-1 gap-4 overflow-y-auto px-4 py-4 sm:px-6 lg:grid-cols-[300px_minmax(0,1fr)] xl:grid-cols-[320px_minmax(0,1fr)_320px] xl:overflow-hidden">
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
                openRenewalContractIds={openRenewalContractIds}
              />

              <ContractDetail
                contract={detailQuery.data}
                isLoading={selectedContractId !== null && detailQuery.isLoading}
                isError={detailQuery.isError}
                isNotFound={isDetailNotFound}
                hasAnyContracts={firstPageItems.length > 0}
                onViewSource={(versionId) => setViewerVersionId(versionId)}
                onEdit={canWrite ? () => setMaintenanceDialog("edit") : undefined}
                onUploadVersion={canWrite ? () => setMaintenanceDialog("upload") : undefined}
                allowUploadDuringRenewal={
                  activeRenewalCase?.status === "OPEN" ||
                  activeRenewalCase?.status === "IN_REVIEW"
                }
                onSubmitForReview={
                  canWrite && detailQuery.data?.status === "DRAFT"
                    ? () => {
                        const target = detailQuery.data;
                        if (!target) return;
                        setSubmittingForReview(true);
                        void submitContractForReview(target.id, target.version)
                          .then(() => refreshAfterContractChange())
                          .finally(() => setSubmittingForReview(false));
                      }
                    : undefined
                }
                submittingForReview={submittingForReview}
                onContinueSetup={
                  canWrite && detailQuery.data
                    ? () => {
                        setResumeContract(detailQuery.data ?? null);
                        handleSelectView("create-contract");
                      }
                    : undefined
                }
                showReviewButton={canReviewRole}
                onReview={
                  hasPendingReview ? () => setMaintenanceDialog("review") : undefined
                }
                reviewDisabledReason="No pending review assigned to you"
                renewalSection={
                  detailQuery.data ? (
                    <RenewalSection
                      contract={detailQuery.data}
                      currentUser={user}
                      renewalCase={activeRenewalCase}
                      onStartRenewal={() => setMaintenanceDialog("start-renewal")}
                      onAssignReviewers={() => setMaintenanceDialog("assign-reviewers")}
                      onResubmit={() => setMaintenanceDialog("resubmit-renewal")}
                      onRecommend={() => setMaintenanceDialog("recommend")}
                      onDecide={() => setMaintenanceDialog("decide-renewal")}
                      onRecordNotice={() => setMaintenanceDialog("record-notice")}
                    />
                  ) : undefined
                }
              />

              <aside
                aria-label="Approvals and activity"
                className="grid min-h-0 grid-rows-2 gap-4"
              >
                <ApprovalsPanel
                  approvals={detailQuery.data?.approvals}
                  isLoading={selectedContractId !== null && detailQuery.isLoading}
                  isPostApproval={Boolean(
                    detailQuery.data &&
                      ["SIGNED", "ACTIVE", "TERMINATED"].includes(detailQuery.data.status),
                  )}
                  onManage={
                    canWrite &&
                    detailQuery.data &&
                    !["SIGNED", "ACTIVE", "TERMINATED"].includes(detailQuery.data.status)
                      ? () => setMaintenanceDialog("approvers")
                      : undefined
                  }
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

      {maintenanceDialog === "edit" && detailQuery.data && (
        <EditContractModal
          contract={detailQuery.data}
          isAdmin={isAdmin}
          onClose={closeMaintenanceDialog}
          onSaved={() => void handleContractMaintained()}
          onReload={() => void handleContractMaintained()}
        />
      )}
      {maintenanceDialog === "upload" && detailQuery.data && (
        <UploadVersionModal
          contract={detailQuery.data}
          onClose={closeMaintenanceDialog}
          onUploaded={() => void handleContractMaintained()}
        />
      )}
      {maintenanceDialog === "approvers" && detailQuery.data && (
        <ManageApproversModal
          contract={detailQuery.data}
          onClose={closeMaintenanceDialog}
          onSaved={() => void handleContractMaintained()}
        />
      )}
      {maintenanceDialog === "review" && detailQuery.data && (
        <ReviewPanelModal
          contract={detailQuery.data}
          pendingApproval={pendingApproval}
          pendingRenewalReview={pendingRenewalReview}
          renewalCase={activeRenewalCase}
          onViewSource={(versionId) => setViewerVersionId(versionId)}
          onClose={closeMaintenanceDialog}
          onSubmitted={() => void refreshAfterContractChange()}
        />
      )}
      {maintenanceDialog === "start-renewal" && detailQuery.data && (
        <StartRenewalModal
          contract={detailQuery.data}
          onClose={closeMaintenanceDialog}
          onSuccess={() => void handleContractMaintained()}
        />
      )}
      {maintenanceDialog === "assign-reviewers" &&
        detailQuery.data &&
        activeRenewalCase && (
          <AssignRenewalReviewersModal
            contract={detailQuery.data}
            renewalCase={activeRenewalCase}
            onClose={closeMaintenanceDialog}
            onSuccess={() => void handleContractMaintained()}
          />
        )}
      {maintenanceDialog === "resubmit-renewal" &&
        detailQuery.data &&
        activeRenewalCase && (
          <ResubmitRenewalModal
            contract={detailQuery.data}
            renewalCase={activeRenewalCase}
            onClose={closeMaintenanceDialog}
            onSuccess={() => void handleContractMaintained()}
          />
        )}
      {maintenanceDialog === "recommend" && activeRenewalCase && (
        <RecommendationModal
          renewalCase={activeRenewalCase}
          onClose={closeMaintenanceDialog}
          onSuccess={() => void handleContractMaintained()}
        />
      )}
      {maintenanceDialog === "decide-renewal" &&
        detailQuery.data &&
        activeRenewalCase && (
          <FinalDecisionModal
            contract={detailQuery.data}
            renewalCase={activeRenewalCase}
            onClose={closeMaintenanceDialog}
            onSuccess={() => void handleContractMaintained()}
          />
        )}
      {maintenanceDialog === "record-notice" && activeRenewalCase && (
        <NoticeProofModal
          renewalCase={activeRenewalCase}
          onClose={closeMaintenanceDialog}
          onSuccess={() => void handleContractMaintained()}
        />
      )}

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

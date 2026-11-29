import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import {
  ApiError,
  fetchContractActivity,
  fetchContractDetail,
  fetchContractReviewReadiness,
  fetchContracts,
  fetchDueReviews,
  fetchWorkspaceSummary,
  submitReviewCycle,
  withRequestConcurrency,
  type BucketFilter,
  type ContractDetail as ContractDetailModel,
  type ContractListItem,
  type ReviewCycle,
  type ReviewCyclePurpose,
  type ReviewStep,
  type UserSummary,
} from "../api";
import { ActivityFeed } from "../components/contracts/ActivityFeed";
import { AssignStepsModal } from "../components/contracts/AssignStepsModal";
import { ContractDetail } from "../components/contracts/ContractDetail";
import { ContractList } from "../components/contracts/ContractList";
import { CreateContractWizard } from "../components/contracts/CreateContractWizard";
import { DelegateStepModal } from "../components/contracts/DelegateStepModal";
import { DocumentViewer } from "../components/contracts/DocumentViewer";
import { EditContractModal } from "../components/contracts/EditContractModal";
import { OpenCycleModal } from "../components/contracts/OpenCycleModal";
import { RecordNoticeModal } from "../components/contracts/RecordNoticeModal";
import { RenewalOutcomeModal } from "../components/contracts/RenewalOutcomeModal";
import { ResubmitCycleModal } from "../components/contracts/ResubmitCycleModal";
import { ReviewCyclePanel } from "../components/contracts/ReviewCyclePanel";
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
import { createIdempotencyKey } from "../api";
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
    | "open-cycle"
    | "assign-steps"
    | "resubmit-cycle"
    | "review"
    | "delegate-step"
    | "renewal-outcome"
    | "record-notice"
    | null
  >(null);
  const [defaultCyclePurpose, setDefaultCyclePurpose] =
    useState<ReviewCyclePurpose>("INITIAL_APPROVAL");
  const [activeModalCycle, setActiveModalCycle] = useState<ReviewCycle | null>(null);
  const [delegateTargetStep, setDelegateTargetStep] = useState<ReviewStep | null>(null);
  const [submittingCycle, setSubmittingCycle] = useState(false);
  const queryClient = useQueryClient();
  const [resumeContract, setResumeContract] = useState<ContractDetailModel | null>(null);

  async function refreshAfterContractChange() {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["contract-detail"] }),
      queryClient.invalidateQueries({ queryKey: ["contract-readiness"] }),
      queryClient.invalidateQueries({ queryKey: ["due-reviews"] }),
      queryClient.invalidateQueries({ queryKey: ["review-view"] }),
      queryClient.invalidateQueries({ queryKey: ["contracts"] }),
      queryClient.invalidateQueries({ queryKey: ["workspace-summary"] }),
      queryClient.invalidateQueries({ queryKey: ["contract-activity"] }),
      queryClient.invalidateQueries({ queryKey: ["contract-versions"] }),
    ]);
  }

  function closeMaintenanceDialog() {
    setMaintenanceDialog(null);
    setActiveModalCycle(null);
    setDelegateTargetStep(null);
  }

  async function handleContractMaintained() {
    closeMaintenanceDialog();
    await refreshAfterContractChange();
  }

  const dueReviewsQuery = useQuery({
    queryKey: ["due-reviews"],
    queryFn: () => fetchDueReviews(365),
    retry: false,
  });

  const openRenewalContractIds = useMemo(() => {
    const ids = new Set<string>();
    for (const item of dueReviewsQuery.data ?? []) {
      if (
        item.cycle_purpose === "RENEWAL" &&
        (item.cycle_status === "OPEN" ||
          item.cycle_status === "IN_REVIEW" ||
          item.cycle_status === "RETURNED")
      ) {
        ids.add(item.contract_id);
      }
    }
    return ids;
  }, [dueReviewsQuery.data]);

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

  const readinessQuery = useQuery({
    queryKey: ["contract-readiness", selectedContractId],
    queryFn: () => {
      if (!selectedContractId) throw new Error("No contract selected");
      return fetchContractReviewReadiness(selectedContractId);
    },
    enabled: selectedContractId !== null && detailQuery.isSuccess,
    retry: false,
  });

  const currentCycle =
    readinessQuery.data?.cycle ?? detailQuery.data?.current_cycle ?? null;
  const modalCycle = activeModalCycle ?? currentCycle;

  const activeUserStep = useMemo(
    () =>
      currentCycle?.status === "IN_REVIEW"
        ? currentCycle.steps.find(
            (s) => s.reviewer_user_id === user.id && s.status === "IN_REVIEW",
          )
        : undefined,
    [currentCycle, user.id],
  );

  const canReviewRole = user.role !== "BUSINESS_OWNER" && !isAdmin;
  const hasPendingReview = Boolean(activeUserStep);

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
                allowUploadDuringCycle={
                  currentCycle?.status === "OPEN" ||
                  currentCycle?.status === "IN_REVIEW" ||
                  currentCycle?.status === "RETURNED"
                }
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
                  hasPendingReview && currentCycle
                    ? () => {
                        setActiveModalCycle(currentCycle);
                        setMaintenanceDialog("review");
                      }
                    : undefined
                }
                reviewDisabledReason="No active review step assigned to you"
              />

              <aside
                aria-label="Review cycle and activity"
                className="grid min-h-0 grid-rows-[auto_1fr] gap-4"
              >
                {detailQuery.data ? (
                  <ReviewCyclePanel
                    contract={detailQuery.data}
                    currentUser={user}
                    readiness={readinessQuery.data}
                    submittingCycle={submittingCycle}
                    onOpenCycle={(purpose) => {
                      setDefaultCyclePurpose(purpose);
                      setMaintenanceDialog("open-cycle");
                    }}
                    onManageSteps={(cycle) => {
                      setActiveModalCycle(cycle);
                      setMaintenanceDialog("assign-steps");
                    }}
                    onSubmitCycle={(cycle) => {
                      setSubmittingCycle(true);
                      void withRequestConcurrency(
                        { idempotencyKey: createIdempotencyKey(), ifMatch: cycle.version },
                        () => submitReviewCycle(cycle.id, cycle.version),
                      )
                        .then(() => refreshAfterContractChange())
                        .finally(() => setSubmittingCycle(false));
                    }}
                    onResubmitCycle={(cycle) => {
                      setActiveModalCycle(cycle);
                      setMaintenanceDialog("resubmit-cycle");
                    }}
                    onOpenReviewScreen={(cycle) => {
                      setActiveModalCycle(cycle);
                      setMaintenanceDialog("review");
                    }}
                    onDelegateStep={(cycle, step) => {
                      setActiveModalCycle(cycle);
                      setDelegateTargetStep(step);
                      setMaintenanceDialog("delegate-step");
                    }}
                    onRecordRenewalOutcome={(cycle) => {
                      setActiveModalCycle(cycle);
                      setMaintenanceDialog("renewal-outcome");
                    }}
                    onRecordNoticeProof={(cycle) => {
                      setActiveModalCycle(cycle);
                      setMaintenanceDialog("record-notice");
                    }}
                  />
                ) : (
                  <section
                    aria-label="Review cycle"
                    className="rounded-md border border-(--color-border) bg-(--color-card) p-4 text-xs text-(--color-muted-foreground)"
                  >
                    Select a contract to inspect its review cycle.
                  </section>
                )}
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
      {maintenanceDialog === "open-cycle" && detailQuery.data && (
        <OpenCycleModal
          contract={detailQuery.data}
          defaultPurpose={defaultCyclePurpose}
          onClose={closeMaintenanceDialog}
          onCreated={() => void handleContractMaintained()}
        />
      )}
      {maintenanceDialog === "assign-steps" &&
        detailQuery.data &&
        modalCycle && (
          <AssignStepsModal
            contract={detailQuery.data}
            cycle={modalCycle}
            readiness={readinessQuery.data}
            onClose={closeMaintenanceDialog}
            onSaved={() => void handleContractMaintained()}
            onReload={() => void refreshAfterContractChange()}
          />
        )}
      {maintenanceDialog === "resubmit-cycle" &&
        detailQuery.data &&
        modalCycle && (
          <ResubmitCycleModal
            contract={detailQuery.data}
            cycle={modalCycle}
            onClose={closeMaintenanceDialog}
            onResubmitted={() => void handleContractMaintained()}
            onReload={() => void refreshAfterContractChange()}
          />
        )}
      {maintenanceDialog === "review" &&
        detailQuery.data &&
        modalCycle && (
          <ReviewPanelModal
            contract={detailQuery.data}
            cycle={modalCycle}
            currentUser={user}
            onViewSource={(versionId) => setViewerVersionId(versionId)}
            onClose={closeMaintenanceDialog}
            onSubmitted={() => void refreshAfterContractChange()}
          />
        )}
      {maintenanceDialog === "delegate-step" &&
        detailQuery.data &&
        modalCycle &&
        delegateTargetStep && (
          <DelegateStepModal
            contract={detailQuery.data}
            cycle={modalCycle}
            step={delegateTargetStep}
            onClose={closeMaintenanceDialog}
            onDelegated={() => void handleContractMaintained()}
          />
        )}
      {maintenanceDialog === "renewal-outcome" &&
        detailQuery.data &&
        modalCycle && (
          <RenewalOutcomeModal
            contract={detailQuery.data}
            cycle={modalCycle}
            onClose={closeMaintenanceDialog}
            onSaved={() => void handleContractMaintained()}
            onReload={() => void refreshAfterContractChange()}
          />
        )}
      {maintenanceDialog === "record-notice" &&
        detailQuery.data &&
        modalCycle && (
          <RecordNoticeModal
            contract={detailQuery.data}
            cycle={modalCycle}
            onClose={closeMaintenanceDialog}
            onSaved={() => void handleContractMaintained()}
            onReload={() => void refreshAfterContractChange()}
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

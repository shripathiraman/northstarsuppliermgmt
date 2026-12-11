import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { MessageSquare } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ApiError,
  exportContractsCsv,
  fetchContractActivity,
  fetchContractDetail,
  fetchContractReviewReadiness,
  fetchContracts,
  fetchDueReviews,
  fetchSuppliers,
  fetchUserLookup,
  fetchWorkspaceSummary,
  sendAssistantTurn,
  submitReviewCycle,
  withRequestConcurrency,
  type AssistantScope,
  type BucketFilter,
  type ContractDetail as ContractDetailModel,
  type ContractListItem,
  type RagCitation,
  type ReviewCycle,
  type ReviewCyclePurpose,
  type ReviewStep,
  type UserSummary,
} from "../api";
import type { AssistantMessage } from "../components/assistant/AssistantConversation";
import { AssistantLauncher } from "../components/assistant/AssistantLauncher";
import {
  AssistantPanel,
  type ActiveScopeChip,
} from "../components/assistant/AssistantPanel";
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
import {
  ContractListFilters,
  DEFAULT_CONTRACT_FILTERS,
  parseContractFiltersFromSearch,
  serializeContractFiltersToSearch,
  type ContractFilterState,
} from "../components/contracts/ContractListFilters";
import { EmailLogPage } from "./EmailLogPage";
import {
  DASHBOARD_SUMMARY_QUERY_KEY,
  DashboardPage,
  type OpenWorkspaceTarget,
} from "./DashboardPage";
import { AskNorthstarPage } from "./AskNorthstarPage";
import { ContractPage } from "./ContractPage";
import { DocumentsPage } from "./DocumentsPage";
import { SupplierPage } from "./SupplierPage";
import { createIdempotencyKey } from "../api";
import {
  type AppRouteView,
  normalizePathname,
  resolveRouteFromPath,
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

  const [activeView, setActiveView] = useState<AppRouteView>(
    () =>
      resolveRouteFromPath(window.location.pathname, { canWrite, isAdmin }).view,
  );
  const [routeContractId, setRouteContractId] = useState<string | null>(
    () =>
      resolveRouteFromPath(window.location.pathname, { canWrite, isAdmin })
        .contractId ?? null,
  );
  const [routeSupplierId, setRouteSupplierId] = useState<string | null>(
    () =>
      resolveRouteFromPath(window.location.pathname, { canWrite, isAdmin })
        .supplierId ?? null,
  );
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const returnToMyReviewsRef = useRef(false);

  useEffect(() => {
    const syncFromLocation = () => {
      const resolved = resolveRouteFromPath(
        window.location.pathname,
        { canWrite, isAdmin },
      );
      setActiveView(resolved.view);
      setRouteContractId(resolved.contractId ?? null);
      setRouteSupplierId(resolved.supplierId ?? null);
      if (resolved.view === "my-reviews") {
        setActiveBucket("AWAITING_ME");
      } else if (resolved.view === "workspace") {
        setActiveBucket(null);
        setFilters(parseContractFiltersFromSearch(window.location.search));
      }
      if (normalizePathname(window.location.pathname) !== resolved.canonicalPath) {
        window.history.replaceState(
          { view: resolved.view },
          "",
          `${resolved.canonicalPath}${resolved.view === "workspace" ? window.location.search : ""}`,
        );
      }
    };

    syncFromLocation();
    window.addEventListener("popstate", syncFromLocation);
    return () => window.removeEventListener("popstate", syncFromLocation);
  }, [canWrite, isAdmin]);

  function handleSelectView(nextView: WorkspaceView) {
    const resolved = resolveRouteFromPath(
      VIEW_PATHS[nextView],
      { canWrite, isAdmin },
    );
    setActiveView(resolved.view);
    setRouteContractId(null);
    setRouteSupplierId(null);
    returnToMyReviewsRef.current = false;
    if (nextView === "my-reviews") {
      setActiveBucket("AWAITING_ME");
    } else if (nextView === "workspace") {
      setActiveBucket(null);
    }
    if (normalizePathname(window.location.pathname) !== resolved.canonicalPath) {
      window.history.pushState({ view: resolved.view }, "", resolved.canonicalPath);
    }
  }

  function handleNavigateToContract(contractId: string) {
    returnToMyReviewsRef.current = activeView === "my-reviews";
    const nextPath = `/contracts/${encodeURIComponent(contractId)}`;
    setActiveView("contract-detail");
    setRouteContractId(contractId);
    setRouteSupplierId(null);
    if (normalizePathname(window.location.pathname) !== nextPath) {
      window.history.pushState({ view: "contract-detail", contractId }, "", nextPath);
    }
  }

  function handleNavigateToSupplier(supplierId: string) {
    const nextPath = `/suppliers/${encodeURIComponent(supplierId)}`;
    setActiveView("supplier-detail");
    setRouteSupplierId(supplierId);
    setRouteContractId(null);
    if (normalizePathname(window.location.pathname) !== nextPath) {
      window.history.pushState({ view: "supplier-detail", supplierId }, "", nextPath);
    }
  }

  const [searchInput, setSearchInput] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [activeBucket, setActiveBucket] = useState<BucketFilter | null>(() =>
    window.location.pathname === VIEW_PATHS["my-reviews"] ? "AWAITING_ME" : null,
  );
  const [filters, setFilters] = useState<ContractFilterState>(() =>
    parseContractFiltersFromSearch(window.location.search),
  );
  const [exportingCsv, setExportingCsv] = useState(false);
  const [page, setPage] = useState(1);
  const [extraPages, setExtraPages] = useState<ContractListItem[]>([]);
  const [selectedContractId, setSelectedContractId] = useState<string | null>(
    null,
  );
  const [viewerVersionId, setViewerVersionId] = useState<string | null>(null);
  const [askCitation, setAskCitation] = useState<RagCitation | null>(null);

  useEffect(() => {
    if (activeView !== "my-reviews") return;
    setActiveBucket("AWAITING_ME");
    setFilters(DEFAULT_CONTRACT_FILTERS);
    setSearchInput("");
    setDebouncedQuery("");
    setPage(1);
    setExtraPages([]);
    setSelectedContractId(null);
  }, [activeView]);

  // CC-11: browser-memory-only Northstar Assistant state (cleared on New chat, reload, or sign-out)
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [assistantMessages, setAssistantMessages] = useState<AssistantMessage[]>([]);
  const [assistantLoading, setAssistantLoading] = useState(false);
  const [assistantError, setAssistantError] = useState<string | null>(null);
  const [assistantLastRouter, setAssistantLastRouter] = useState<"groq" | "rules" | null>(null);
  const [lastFailedQuestion, setLastFailedQuestion] = useState<string | null>(null);
  const [clearedScopeKey, setClearedScopeKey] = useState<string | null>(null);
  const launcherRef = useRef<HTMLButtonElement | null>(null);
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
      queryClient.invalidateQueries({ queryKey: [DASHBOARD_SUMMARY_QUERY_KEY] }),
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
    queryKey: ["contracts", user.id, activeBucket, debouncedQuery, filters, page],
    queryFn: () =>
      fetchContracts({
        bucket: activeBucket,
        q: debouncedQuery || undefined,
        status: filters.status.length ? filters.status : undefined,
        category: filters.category.length ? filters.category : undefined,
        supplier_id: filters.supplierId || undefined,
        owner_id: filters.ownerId || undefined,
        mine: filters.mine || undefined,
        value_min: filters.valueMin || undefined,
        value_max: filters.valueMax || undefined,
        sort: filters.sort,
        order: filters.order,
        page,
        size: PAGE_SIZE,
      }),
    placeholderData: keepPreviousData,
  });

  const filterSuppliersQuery = useQuery({
    queryKey: ["filter-suppliers"],
    queryFn: () => fetchSuppliers({ size: 100 }),
    enabled: activeView === "workspace" || activeView === "my-reviews",
  });

  const filterUsersQuery = useQuery({
    queryKey: ["filter-owners"],
    queryFn: () => fetchUserLookup(),
    enabled: activeView === "workspace" || activeView === "my-reviews",
  });

  function handleFiltersChange(next: ContractFilterState) {
    setFilters(next);
    setPage(1);
    setExtraPages([]);
    if (activeView === "workspace") {
      const qs = serializeContractFiltersToSearch(next);
      const nextUrl = qs ? `${VIEW_PATHS.workspace}?${qs}` : VIEW_PATHS.workspace;
      window.history.replaceState({ view: "workspace" }, "", nextUrl);
    }
  }

  async function handleExportCsv() {
    setExportingCsv(true);
    try {
      const result = await exportContractsCsv({
        bucket: activeBucket,
        q: debouncedQuery || undefined,
        status: filters.status.length ? filters.status : undefined,
        category: filters.category.length ? filters.category : undefined,
        supplier_id: filters.supplierId || undefined,
        owner_id: filters.ownerId || undefined,
        mine: filters.mine || undefined,
        value_min: filters.valueMin || undefined,
        value_max: filters.valueMax || undefined,
        sort: filters.sort,
        order: filters.order,
      });
      const blobUrl = URL.createObjectURL(result.blob);
      const a = document.createElement("a");
      a.href = blobUrl;
      a.download = result.fileName || "contracts-export.csv";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(blobUrl);
    } finally {
      setExportingCsv(false);
    }
  }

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

  const activeContractId =
    activeView === "contract-detail" ? routeContractId : selectedContractId;

  const detailQuery = useQuery({
    queryKey: ["contract-detail", activeContractId],
    queryFn: () => {
      if (!activeContractId) {
        throw new Error("No contract selected");
      }
      return fetchContractDetail(activeContractId);
    },
    enabled: activeContractId !== null,
  });

  const activeScopeChip: ActiveScopeChip | null = useMemo(() => {
    if (activeView === "contract-detail" && detailQuery.data) {
      const key = `contract:${detailQuery.data.id}`;
      if (clearedScopeKey === key) return null;
      return {
        scope: { type: "contract", id: detailQuery.data.id },
        label: detailQuery.data.contract_ref,
      };
    }
    if (activeView === "supplier-detail" && routeSupplierId) {
      const key = `supplier:${routeSupplierId}`;
      if (clearedScopeKey === key) return null;
      return {
        scope: { type: "supplier", id: routeSupplierId },
        label: "Current supplier",
      };
    }
    return null;
  }, [activeView, detailQuery.data, routeSupplierId, clearedScopeKey]);

  const handleCloseAssistant = useCallback(() => {
    setAssistantOpen(false);
    setTimeout(() => launcherRef.current?.focus(), 0);
  }, []);

  useEffect(() => {
    function onGlobalKeyDown(e: globalThis.KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key === "/") {
        e.preventDefault();
        setAssistantOpen((prev) => {
          const next = !prev;
          if (!next) {
            setTimeout(() => launcherRef.current?.focus(), 0);
          }
          return next;
        });
      }
    }
    window.addEventListener("keydown", onGlobalKeyDown);
    return () => window.removeEventListener("keydown", onGlobalKeyDown);
  }, []);

  async function handleAssistantSend(questionText: string) {
    const trimmed = questionText.trim();
    if (!trimmed || assistantLoading) return;

    const userMsgId = `u-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    const priorUserQuestions = assistantMessages
      .filter((m) => m.role === "user")
      .map((m) => m.text);
    const questionsPayload = [...priorUserQuestions, trimmed].slice(-6);

    setAssistantMessages((prev) => [
      ...prev,
      { id: userMsgId, role: "user", text: trimmed },
    ]);
    setAssistantError(null);
    setLastFailedQuestion(null);
    setAssistantLoading(true);

    try {
      const scope: AssistantScope | null = activeScopeChip?.scope ?? null;
      const resp = await sendAssistantTurn({
        questions: questionsPayload,
        scope,
      });
      setAssistantLastRouter(resp.router);
      setAssistantMessages((prev) => {
        const updated = prev.map((m) =>
          m.id === userMsgId
            ? { ...m, standaloneQuestion: resp.standalone_question }
            : m,
        );
        return [
          ...updated,
          {
            id: `a-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
            role: "assistant",
            text: resp.rag?.answer ?? resp.refusal?.message ?? "",
            response: resp,
          },
        ];
      });
    } catch (err) {
      setLastFailedQuestion(trimmed);
      setAssistantError(
        err instanceof ApiError
          ? err.message
          : "Unable to reach Northstar Assistant right now.",
      );
    } finally {
      setAssistantLoading(false);
    }
  }

  function handleAssistantNewChat() {
    setAssistantMessages([]);
    setAssistantError(null);
    setLastFailedQuestion(null);
    setAssistantLastRouter(null);
  }

  function handleAssistantNavigatePath(path: string) {
    const resolved = resolveRouteFromPath(path, { canWrite, isAdmin });
    if (resolved.view === "contract-detail" && resolved.contractId) {
      handleNavigateToContract(resolved.contractId);
      return;
    }
    if (resolved.view === "supplier-detail" && resolved.supplierId) {
      handleNavigateToSupplier(resolved.supplierId);
      return;
    }
    if (
      resolved.view !== "contract-detail" &&
      resolved.view !== "supplier-detail"
    ) {
      handleSelectView(resolved.view);
    }
  }

  const readinessQuery = useQuery({
    queryKey: ["contract-readiness", activeContractId],
    queryFn: () => {
      if (!activeContractId) throw new Error("No contract selected");
      return fetchContractReviewReadiness(activeContractId);
    },
    enabled: activeContractId !== null && detailQuery.isSuccess,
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

  // CC-12 §4.3: Overview cards open the Workspace list with the matching bucket/filters.
  function handleOpenWorkspace({ bucket, filters: nextFilters }: OpenWorkspaceTarget) {
    const merged: ContractFilterState = { ...DEFAULT_CONTRACT_FILTERS, ...nextFilters };
    const opensMyReviews = bucket === "AWAITING_ME" && !nextFilters;
    setActiveBucket(bucket ?? null);
    setFilters(merged);
    setSearchInput("");
    setDebouncedQuery("");
    setPage(1);
    setExtraPages([]);
    setActiveView(opensMyReviews ? "my-reviews" : "workspace");
    setRouteContractId(null);
    setRouteSupplierId(null);
    returnToMyReviewsRef.current = false;
    const qs = serializeContractFiltersToSearch(merged);
    const nextPath = opensMyReviews ? VIEW_PATHS["my-reviews"] : VIEW_PATHS.workspace;
    window.history.pushState(
      { view: opensMyReviews ? "my-reviews" : "workspace" },
      "",
      !opensMyReviews && qs ? `${nextPath}?${qs}` : nextPath,
    );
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

  // AC-12.7 / CC-07 S-C2: one-click link from a notification opens /contracts/:id.
  function handleOpenContractFromNotification(contractId: string) {
    handleNavigateToContract(contractId);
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
          {(activeView === "workspace" || activeView === "my-reviews") && (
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
      <div className="flex min-h-0 min-w-0 flex-1 overflow-hidden">
        <Sidebar
          activeView={
            activeView === "contract-detail"
              ? "workspace"
              : activeView === "supplier-detail"
                ? "suppliers"
                : activeView
          }
          canWrite={canWrite}
          isAdmin={isAdmin}
          collapsed={sidebarCollapsed}
          onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
          onSelectView={handleSelectView}
        />

        <main className="min-h-0 min-w-0 flex-1 overflow-x-hidden overflow-y-auto">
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
          <SuppliersView
            canWrite={canWrite}
            onOpenSupplier={handleNavigateToSupplier}
          />
        ) : activeView === "supplier-detail" && routeSupplierId ? (
          <div className="min-h-0 flex-1 overflow-y-auto p-4 sm:p-6">
            <SupplierPage
              supplierId={routeSupplierId}
              canWrite={canWrite}
              onBack={() => handleSelectView("suppliers")}
              onOpenContract={handleNavigateToContract}
            />
          </div>
        ) : activeView === "contract-detail" && routeContractId ? (
          <div className="min-h-0 flex-1 overflow-y-auto p-4 sm:p-6">
            <ContractPage
              contractId={routeContractId}
              contract={detailQuery.data}
              isLoading={detailQuery.isLoading}
              isError={detailQuery.isError}
              isNotFound={isDetailNotFound}
              currentUser={user}
              readiness={readinessQuery.data}
              submittingCycle={submittingCycle}
              onBack={() => handleSelectView(returnToMyReviewsRef.current ? "my-reviews" : "workspace")}
              onOpenSupplier={handleNavigateToSupplier}
              onViewSource={(versionId) => setViewerVersionId(versionId)}
              onEdit={canWrite ? () => setMaintenanceDialog("edit") : undefined}
              onUploadVersion={
                canWrite ? () => setMaintenanceDialog("upload") : undefined
              }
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
            {detailQuery.data && (
              <div className="mx-auto mt-6 w-full max-w-6xl">
                <div className="flex flex-col items-start gap-3 rounded-sm border border-(--color-border) bg-(--color-card) px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
                  <div className="min-w-0">
                    <h3 className="text-sm font-bold text-(--color-foreground)">
                      Ask about this contract
                    </h3>
                    <p className="text-xs text-(--color-muted-foreground)">
                      Open Northstar Assistant scoped to {detailQuery.data.contract_ref}.
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setClearedScopeKey(null);
                      setAssistantOpen(true);
                    }}
                    className="inline-flex w-full cursor-pointer items-center justify-center gap-1.5 rounded-sm bg-(--color-accent) px-3 py-1.5 text-xs font-semibold text-(--color-on-accent) hover:opacity-90 sm:w-auto"
                  >
                    <MessageSquare className="h-3.5 w-3.5" aria-hidden="true" />
                    Ask about this contract
                  </button>
                </div>
              </div>
            )}
          </div>
        ) : activeView === "ask" ? (
          <AskNorthstarPage
            messages={assistantMessages}
            loading={assistantLoading}
            error={assistantError}
            lastRouter={assistantLastRouter}
            onNewChat={handleAssistantNewChat}
            onSend={(q) => void handleAssistantSend(q)}
            onRetry={() => {
              if (lastFailedQuestion) void handleAssistantSend(lastFailedQuestion);
            }}
            onNavigateContract={handleNavigateToContract}
            onNavigateSupplier={handleNavigateToSupplier}
            onNavigatePath={handleAssistantNavigatePath}
          />
        ) : activeView === "documents" ? (
          <DocumentsPage currentUser={user} />
        ) : activeView === "email-log" ? (
          <EmailLogPage
            isAdmin={isAdmin}
            canRunReminders={canWrite}
            onOpenContract={handleNavigateToContract}
          />
        ) : activeView === "overview" ? (
          <DashboardPage
            userId={user.id}
            onOpenWorkspace={handleOpenWorkspace}
            onOpenContract={handleNavigateToContract}
          />
        ) : activeView === "users" && isAdmin ? (
          <UsersView currentUserId={user.id} />
        ) : (
          <div className="flex min-h-0 min-w-0 flex-1 flex-col">
            {activeView === "my-reviews" ? (
              <div className="px-4 pt-4 sm:px-6">
                <h1 className="text-lg font-bold tracking-tight text-(--color-foreground)">My reviews</h1>
                <p className="text-xs text-(--color-muted-foreground)">Review steps currently assigned to you</p>
              </div>
            ) : (
              <StatusTiles
                summary={summaryQuery.data}
                isLoading={summaryQuery.isLoading}
                isError={summaryQuery.isError}
                activeBucket={activeBucket}
                onToggleBucket={handleToggleBucket}
                onRetry={() => void summaryQuery.refetch()}
              />
            )}

            <div className="px-4 pt-3 sm:px-6">
              <ContractListFilters
                filters={filters}
                suppliers={filterSuppliersQuery.data?.items ?? []}
                owners={
                  Array.isArray(filterUsersQuery.data)
                    ? filterUsersQuery.data
                    : []
                }
                exporting={exportingCsv}
                onChange={handleFiltersChange}
                onExportCsv={() => void handleExportCsv()}
              />
            </div>

            <div className="grid min-h-0 flex-1 grid-cols-1 gap-4 overflow-y-auto px-4 py-4 sm:px-6 lg:grid-cols-[300px_minmax(0,1fr)] xl:grid-cols-[320px_minmax(0,1fr)_320px] xl:overflow-hidden">
              <ContractList
                items={firstPageItems}
                total={totalContracts}
                selectedId={selectedContractId}
                activeSearch={searchInput}
                activeBucket={activeBucket}
                emptyMessage={activeView === "my-reviews" ? "No reviews are waiting for you." : undefined}
                isLoading={listQuery.isLoading && page === 1}
                isError={listQuery.isError}
                isLoadingMore={listQuery.isFetching && page > 1}
                onSelect={setSelectedContractId}
                onOpenContract={handleNavigateToContract}
                onLoadMore={handleLoadMore}
                onClearSearch={handleClearSearch}
                onRetry={() => void listQuery.refetch()}
                openRenewalContractIds={openRenewalContractIds}
              />

              <div className="flex min-h-0 flex-col gap-4 overflow-y-auto">
                <ContractDetail
                  contract={detailQuery.data}
                  isLoading={selectedContractId !== null && detailQuery.isLoading}
                  isError={detailQuery.isError}
                  isNotFound={isDetailNotFound}
                  hasAnyContracts={firstPageItems.length > 0}
                  onViewSource={(versionId) => setViewerVersionId(versionId)}
                  onOpenContractPage={
                    detailQuery.data
                      ? () => {
                          if (detailQuery.data) {
                            handleNavigateToContract(detailQuery.data.id);
                          }
                        }
                      : undefined
                  }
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

                {detailQuery.data ? (
                  <ReviewCyclePanel
                    layout="wide"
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
              </div>

              <aside
                aria-label="Recent activity"
                className="flex min-h-0 flex-col"
              >
                <ActivityFeed
                  events={activityQuery.data}
                  isLoading={
                    selectedContractId !== null && activityQuery.isLoading
                  }
                />
              </aside>
            </div>
          </div>
        )}
        </main>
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

      {askCitation && (
        <DocumentViewer
          contractId={
            askCitation.source_kind === "CONTRACT_VERSION"
              ? askCitation.contract_id ?? undefined
              : undefined
          }
          documentId={
            askCitation.source_kind === "DOCUMENT_VERSION"
              ? askCitation.document_id ?? undefined
              : undefined
          }
          contractTitle={askCitation.title}
          contractRef={askCitation.contract_ref ?? askCitation.owner_label}
          currentVersionId={askCitation.version_id}
          initialVersionId={askCitation.version_id}
          initialPage={askCitation.page_no}
          onClose={() => setAskCitation(null)}
        />
      )}

      {activeView !== "ask" && (
        <AssistantLauncher
          open={assistantOpen}
          buttonRef={launcherRef}
          onClick={() => setAssistantOpen((prev) => !prev)}
        />
      )}

      <AssistantPanel
        open={assistantOpen && activeView !== "ask"}
        messages={assistantMessages}
        loading={assistantLoading}
        error={assistantError}
        lastRouter={assistantLastRouter}
        activeScope={activeScopeChip}
        onClearScope={() => {
          if (activeScopeChip) {
            setClearedScopeKey(
              `${activeScopeChip.scope.type}:${activeScopeChip.scope.id}`,
            );
          }
        }}
        onClose={handleCloseAssistant}
        onDismiss={() => setAssistantOpen(false)}
        onNewChat={handleAssistantNewChat}
        onSend={(q) => void handleAssistantSend(q)}
        onRetry={() => {
          if (lastFailedQuestion) void handleAssistantSend(lastFailedQuestion);
        }}
        onOpenCitation={(cit) => setAskCitation(cit)}
        onNavigateContract={handleNavigateToContract}
        onNavigateSupplier={handleNavigateToSupplier}
        onNavigatePath={handleAssistantNavigatePath}
      />
    </div>
  );
}

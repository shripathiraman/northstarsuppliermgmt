import { keepPreviousData, useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Ban,
  CheckCircle2,
  Circle,
  CircleDot,
  Clock,
  ExternalLink,
  FileText,
  History,
  ListChecks,
  Lock,
  Pencil,
  RefreshCw,
  ShieldAlert,
  SquarePen,
  Upload,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import {
  ApiError,
  type ActivityEvent,
  type AmendmentRegisterItem,
  type ContractDetail as ContractDetailModel,
  type ContractStatus,
  type ContractVersion,
  type DocumentListItem,
  type PaginatedResponse,
  type ReadinessResponse,
  type ReviewCycle,
  type ReviewCyclePurpose,
  type ReviewStep,
  type UserRole,
  type UserSummary,
  fetchContractActivity,
  fetchContractAmendments,
  fetchContractVersions,
  fetchDocuments,
} from "../api";
import { PaginationBar } from "../components/common/PaginationBar";
import { ActivityFeed } from "../components/contracts/ActivityFeed";
import { ReviewCyclePanel } from "../components/contracts/ReviewCyclePanel";
import { ExtractionStatusBadge } from "../components/documents/ExtractionStatusBadge";
import { ManagedDocumentsTable } from "../components/documents/ManagedDocumentsTable";
import { getCountryName } from "../utils/countries";
import {
  formatContractCategory,
  formatContractStatus,
  formatContractType,
  formatCurrency,
  formatDate,
  formatUserRole,
} from "../utils/format";

export type ContractTabId =
  | "overview"
  | "documents"
  | "reviews"
  | "amendments"
  | "activity";

const TABS: { id: ContractTabId; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "documents", label: "Documents" },
  { id: "reviews", label: "Reviews" },
  { id: "amendments", label: "Amendments" },
  { id: "activity", label: "Activity" },
];

function parseTabFromHash(hash: string): ContractTabId {
  const cleaned = hash.replace(/^#/, "").toLowerCase();
  if (
    cleaned === "overview" ||
    cleaned === "documents" ||
    cleaned === "reviews" ||
    cleaned === "amendments" ||
    cleaned === "activity"
  ) {
    return cleaned;
  }
  return "overview";
}

const LIFECYCLE_STEPS: { status: ContractStatus; label: string }[] = [
  { status: "DRAFT", label: "Draft" },
  { status: "IN_REVIEW", label: "In review" },
  { status: "APPROVED", label: "Approved" },
  { status: "SIGNED", label: "Signed" },
  { status: "ACTIVE", label: "Active" },
];

const STATUS_INDEX: Record<ContractStatus, number> = {
  DRAFT: 0,
  IN_REVIEW: 1,
  APPROVED: 2,
  SIGNED: 3,
  ACTIVE: 4,
  TERMINATED: 5,
};

interface ContractPageProps {
  contractId: string;
  contract: ContractDetailModel | undefined;
  isLoading: boolean;
  isError: boolean;
  isNotFound: boolean;
  currentUser: UserSummary;
  readiness?: ReadinessResponse;
  submittingCycle: boolean;
  onBack: () => void;
  onOpenSupplier: (supplierId: string) => void;
  onViewSource: (versionId: string) => void;
  onEdit?: () => void;
  onUploadVersion?: () => void;
  allowUploadDuringCycle?: boolean;
  onContinueSetup?: () => void;
  showReviewButton?: boolean;
  onReview?: () => void;
  reviewDisabledReason?: string;
  onOpenCycle: (defaultPurpose: ReviewCyclePurpose) => void;
  onManageSteps: (cycle: ReviewCycle) => void;
  onSubmitCycle: (cycle: ReviewCycle) => void;
  onResubmitCycle: (cycle: ReviewCycle) => void;
  onOpenReviewScreen: (cycle: ReviewCycle) => void;
  onDelegateStep: (cycle: ReviewCycle, step: ReviewStep) => void;
  onRecordRenewalOutcome: (cycle: ReviewCycle) => void;
  onRecordNoticeProof: (cycle: ReviewCycle) => void;
}

const SECONDARY_BUTTON_CLASS =
  "inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-sm border border-(--color-border) bg-(--color-card) px-3.5 text-xs font-semibold text-(--color-foreground) hover:bg-(--color-surface-subtle) focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)";

export function ContractPage({
  contractId,
  contract,
  isLoading,
  isError,
  isNotFound,
  currentUser,
  readiness,
  submittingCycle,
  onBack,
  onOpenSupplier,
  onViewSource,
  onEdit,
  onUploadVersion,
  allowUploadDuringCycle = false,
  onContinueSetup,
  showReviewButton = false,
  onReview,
  reviewDisabledReason,
  onOpenCycle,
  onManageSteps,
  onSubmitCycle,
  onResubmitCycle,
  onOpenReviewScreen,
  onDelegateStep,
  onRecordRenewalOutcome,
  onRecordNoticeProof,
}: ContractPageProps) {
  const [activeTab, setActiveTab] = useState<ContractTabId>(() =>
    parseTabFromHash(window.location.hash),
  );
  const [attachmentsPage, setAttachmentsPage] = useState(1);
  const [attachmentsPageSize, setAttachmentsPageSize] = useState(25);
  const tabRefs = useRef<Record<ContractTabId, HTMLButtonElement | null>>({
    overview: null,
    documents: null,
    reviews: null,
    amendments: null,
    activity: null,
  });

  useEffect(() => {
    const onHashChange = () => {
      setActiveTab(parseTabFromHash(window.location.hash));
    };
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  useEffect(() => {
    setAttachmentsPage(1);
  }, [contractId]);

  function selectTab(nextTab: ContractTabId) {
    setActiveTab(nextTab);
    const nextHash = `#${nextTab}`;
    if (window.location.hash !== nextHash) {
      window.history.replaceState(
        null,
        "",
        `${window.location.pathname}${window.location.search}${nextHash}`,
      );
    }
  }

  function handleTabKeyDown(
    e: React.KeyboardEvent<HTMLButtonElement>,
    index: number,
  ) {
    let nextIndex: number | null = null;
    if (e.key === "ArrowRight") nextIndex = (index + 1) % TABS.length;
    else if (e.key === "ArrowLeft")
      nextIndex = (index - 1 + TABS.length) % TABS.length;
    else if (e.key === "Home") nextIndex = 0;
    else if (e.key === "End") nextIndex = TABS.length - 1;
    if (nextIndex !== null) {
      e.preventDefault();
      const targetTab = TABS[nextIndex].id;
      selectTab(targetTab);
      tabRefs.current[targetTab]?.focus();
    }
  }

  const versionsQuery = useQuery<ContractVersion[], ApiError>({
    queryKey: ["contractVersions", contractId],
    queryFn: () => fetchContractVersions(contractId),
    enabled: Boolean(contract) && activeTab === "documents",
  });

  const attachmentsQuery = useQuery<PaginatedResponse<DocumentListItem>, ApiError>({
    queryKey: ["contractAttachments", contractId, attachmentsPage, attachmentsPageSize],
    queryFn: () =>
      fetchDocuments({
        owner_type: "CONTRACT",
        contract_id: contractId,
        page: attachmentsPage,
        size: attachmentsPageSize,
      }),
    placeholderData: keepPreviousData,
    enabled: Boolean(contract) && activeTab === "documents",
  });

  const amendmentsQuery = useQuery<AmendmentRegisterItem[], ApiError>({
    queryKey: ["contractAmendments", contractId],
    queryFn: () => fetchContractAmendments(contractId),
    enabled: Boolean(contract) && activeTab === "amendments",
  });

  const activityQuery = useQuery<ActivityEvent[], ApiError>({
    queryKey: ["contractActivity", contractId],
    queryFn: () => fetchContractActivity(contractId, 25),
    enabled: Boolean(contract) && activeTab === "activity",
  });

  if (isLoading) {
    return (
      <div className="mx-auto flex w-full max-w-6xl flex-col gap-4">
        <div className="h-8 w-40 animate-pulse rounded-sm bg-(--color-muted)" />
        <div className="h-36 animate-pulse rounded-md bg-(--color-muted)" />
        <div className="h-64 animate-pulse rounded-md bg-(--color-muted)" />
      </div>
    );
  }

  if (isNotFound) {
    return (
      <section
        aria-label="Contract not found"
        className="mx-auto flex w-full max-w-2xl flex-col items-center justify-center rounded-md border border-(--color-border) bg-(--color-card) p-10 text-center"
      >
        <ShieldAlert
          className="mb-3 h-10 w-10 text-(--color-muted-foreground)"
          aria-hidden="true"
        />
        <h1 className="text-lg font-bold text-(--color-foreground)">
          Not found or you don&apos;t have access
        </h1>
        <p className="mt-1.5 text-sm text-(--color-muted-foreground)">
          This contract does not exist or is not visible to your account.
        </p>
        <button
          type="button"
          onClick={onBack}
          className={`mt-5 ${SECONDARY_BUTTON_CLASS}`}
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back to workspace
        </button>
      </section>
    );
  }

  if (isError || !contract) {
    return (
      <section className="mx-auto flex w-full max-w-2xl flex-col items-center justify-center rounded-md border border-(--color-border) bg-(--color-card) p-10 text-center">
        <p className="text-sm font-medium text-(--color-destructive)">
          Unable to load contract details.
        </p>
        <button
          type="button"
          onClick={onBack}
          className={`mt-4 ${SECONDARY_BUTTON_CLASS}`}
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back to workspace
        </button>
      </section>
    );
  }

  const isTerminated = contract.status === "TERMINATED";
  const isBlockedSupplier = contract.supplier.status === "BLOCKED";
  const currentStepIdx = STATUS_INDEX[contract.status] ?? 0;
  const openCycleOverlay =
    contract.current_cycle &&
    (contract.current_cycle.status === "OPEN" ||
      contract.current_cycle.status === "IN_REVIEW" ||
      contract.current_cycle.status === "RETURNED")
      ? contract.current_cycle.purpose === "AMENDMENT"
        ? "Amendment in progress"
        : contract.current_cycle.purpose === "RENEWAL"
          ? "Renewal in progress"
          : null
      : null;

  // Header shortcut into the existing renewal flow (same rules as the Review cycle panel).
  const canManageCycle =
    contract.owner.id === currentUser.id ||
    currentUser.role === "PROCUREMENT" ||
    currentUser.role === "ADMIN";
  const noActiveCycle =
    !contract.current_cycle ||
    contract.current_cycle.status === "APPROVED" ||
    contract.current_cycle.status === "REJECTED";
  const showStartRenewal =
    canManageCycle &&
    noActiveCycle &&
    (contract.bucket === "AT_RISK" || contract.bucket === "DUE_SOON") &&
    ["APPROVED", "SIGNED", "ACTIVE"].includes(contract.status);

  const uploadBlockedByStatus =
    ["SIGNED", "ACTIVE", "TERMINATED"].includes(contract.status) &&
    !allowUploadDuringCycle;

  return (
    <div className="mx-auto flex w-full max-w-6xl flex-col gap-5 pb-8">
      <div>
        <button
          type="button"
          onClick={onBack}
          className="inline-flex cursor-pointer items-center gap-1.5 text-xs font-semibold text-(--color-muted-foreground) hover:text-(--color-foreground) focus-visible:outline-2 focus-visible:outline-(--color-ring)"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
          Back to workspace
        </button>
      </div>

      {/* Blocked-supplier banner (S6) */}
      {isBlockedSupplier && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-md border border-(--color-danger-border) bg-(--color-danger-bg) px-4 py-3 text-sm text-(--color-danger-fg)"
        >
          <Ban className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <div>
            <p className="font-semibold">
              Supplier is BLOCKED — new amendments, renewals, and RENEW decisions are disabled.
            </p>
            {contract.supplier.status_reason && (
              <p className="mt-0.5 text-xs opacity-90">
                Reason: {contract.supplier.status_reason}
              </p>
            )}
          </div>
        </div>
      )}

      {/* Header card */}
      <section className="rounded-md border border-(--color-border) bg-(--color-card) p-5 md:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs font-bold tracking-wider text-(--color-accent-text)">
                {contract.contract_ref}
              </span>
              <span className="rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-2 py-0.5 text-[11px] font-semibold text-(--color-foreground)">
                {formatContractStatus(contract.status, contract.is_expired)}
              </span>
              {contract.confidential && (
                <span className="inline-flex items-center gap-1 rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) px-2 py-0.5 text-[11px] font-semibold text-(--color-warning-fg)">
                  <Lock className="h-3 w-3" aria-hidden="true" />
                  Confidential
                </span>
              )}
              {openCycleOverlay && (
                <span className="inline-flex items-center gap-1 rounded-sm border border-(--color-info-border) bg-(--color-info-bg) px-2 py-0.5 text-[11px] font-semibold text-(--color-info-fg)">
                  <Clock className="h-3 w-3" aria-hidden="true" />
                  {openCycleOverlay}
                </span>
              )}
            </div>
            <h1 className="mt-1.5 text-xl font-bold text-(--color-foreground)">
              {contract.title}
            </h1>
            <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-(--color-muted-foreground)">
              <span>
                Supplier:{" "}
                <button
                  type="button"
                  onClick={() => onOpenSupplier(contract.supplier.id)}
                  className="cursor-pointer font-semibold text-(--color-accent-text) underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-(--color-ring)"
                >
                  {contract.supplier.name} ({contract.supplier.supplier_code})
                </button>
              </span>
              <span>Owner: {contract.owner.full_name}</span>
              <span>Start: {formatDate(contract.start_date)}</span>
              <span>Expiry: {formatDate(contract.expiry_date)}</span>
              <span>Notice deadline: {formatDate(contract.notice_deadline)}</span>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {showStartRenewal && (
              <button
                type="button"
                disabled={isBlockedSupplier}
                title={
                  isBlockedSupplier
                    ? "Supplier is blocked – renewals are disabled"
                    : "Open a renewal review cycle"
                }
                onClick={() => onOpenCycle("RENEWAL")}
                className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-sm bg-(--color-primary) px-3.5 text-xs font-semibold text-(--color-on-primary) hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                Start renewal
              </button>
            )}
            {onContinueSetup && contract.setup_incomplete && (
              <button
                type="button"
                onClick={onContinueSetup}
                className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-sm bg-(--color-accent) px-3.5 text-xs font-semibold text-(--color-on-accent) hover:opacity-95 focus-visible:outline-2 focus-visible:outline-(--color-ring)"
              >
                <ListChecks className="h-3.5 w-3.5" aria-hidden="true" />
                Continue setup
              </button>
            )}
            {onEdit && (
              <button
                type="button"
                onClick={onEdit}
                className={SECONDARY_BUTTON_CLASS}
              >
                <SquarePen className="h-3.5 w-3.5" aria-hidden="true" />
                Edit
              </button>
            )}
            {onUploadVersion && (
              <button
                type="button"
                disabled={uploadBlockedByStatus}
                title={
                  uploadBlockedByStatus
                    ? `Cannot upload a new version while status is ${formatContractStatus(contract.status, contract.is_expired)}`
                    : "Upload new version"
                }
                onClick={onUploadVersion}
                className={`${SECONDARY_BUTTON_CLASS} disabled:cursor-not-allowed disabled:opacity-50`}
              >
                <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                Upload new version
              </button>
            )}
            {showReviewButton && (
              <button
                type="button"
                disabled={!onReview}
                title={reviewDisabledReason}
                onClick={onReview}
                className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-sm bg-(--color-accent) px-3.5 text-xs font-semibold text-(--color-on-accent) hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-(--color-ring)"
              >
                <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                Review contract
              </button>
            )}
          </div>
        </div>

        {/* Lifecycle stepper */}
        <nav aria-label="Contract lifecycle" className="mt-5 border-t border-(--color-border) pt-4">
          <ol className="flex flex-wrap items-center gap-2 md:gap-3">
            {LIFECYCLE_STEPS.map((step, idx) => {
              const isCurrent = !isTerminated && contract.status === step.status;
              const isCompleted = !isTerminated && currentStepIdx > idx;
              return (
                <li
                  key={step.status}
                  aria-current={isCurrent ? "step" : undefined}
                  className={`inline-flex items-center gap-1.5 rounded-sm border px-2.5 py-1 text-xs font-semibold ${
                    isCurrent
                      ? "border-(--color-accent) bg-(--color-accent-subtle) text-(--color-accent-text)"
                      : isCompleted
                        ? "border-(--color-success-border) bg-(--color-success-bg) text-(--color-success-fg)"
                        : "border-(--color-border) bg-(--color-surface-subtle) text-(--color-muted-foreground)"
                  }`}
                >
                  {isCompleted ? (
                    <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                  ) : isCurrent ? (
                    <CircleDot className="h-3.5 w-3.5" aria-hidden="true" />
                  ) : (
                    <Circle className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  <span>{step.label}</span>
                </li>
              );
            })}
            {(isTerminated || contract.is_expired) && (
              <li
                aria-current="step"
                className="inline-flex items-center gap-1.5 rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-2.5 py-1 text-xs font-semibold text-(--color-danger-fg)"
              >
                <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{isTerminated ? "Terminated" : "Expired"}</span>
              </li>
            )}
          </ol>
        </nav>
      </section>

      {/* Tabs */}
      <div className="rounded-md border border-(--color-border) bg-(--color-card)">
        <div
          role="tablist"
          aria-label="Contract sections"
          className="flex flex-wrap border-b border-(--color-border) px-4"
        >
          {TABS.map((tab, index) => {
            const selected = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                ref={(el) => {
                  tabRefs.current[tab.id] = el;
                }}
                id={`tab-${tab.id}`}
                role="tab"
                type="button"
                aria-selected={selected}
                aria-controls={`panel-${tab.id}`}
                tabIndex={selected ? 0 : -1}
                onClick={() => selectTab(tab.id)}
                onKeyDown={(e) => handleTabKeyDown(e, index)}
                className={`cursor-pointer border-b-2 px-4 py-3 text-sm font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-(--color-ring) ${
                  selected
                    ? "border-(--color-accent) text-(--color-accent-text)"
                    : "border-transparent text-(--color-muted-foreground) hover:text-(--color-foreground)"
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>

        <div
          id={`panel-${activeTab}`}
          role="tabpanel"
          aria-labelledby={`tab-${activeTab}`}
          className="p-5 md:p-6"
        >
          {activeTab === "overview" && (
            <div className="grid gap-4 md:grid-cols-2">
              <div className="rounded-sm border border-(--color-border) bg-(--color-surface-subtle) p-4">
                <h2 className="text-xs font-bold tracking-wider text-(--color-muted-foreground) uppercase">
                  Commercial terms
                </h2>
                <dl className="mt-3 grid grid-cols-2 gap-3 text-sm">
                  <div>
                    <dt className="text-xs text-(--color-muted-foreground)">Type</dt>
                    <dd className="font-semibold text-(--color-foreground)">
                      {formatContractType(contract.contract_type)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-(--color-muted-foreground)">Category</dt>
                    <dd className="font-semibold text-(--color-foreground)">
                      {formatContractCategory(contract.category)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-(--color-muted-foreground)">Value</dt>
                    <dd className="font-semibold text-(--color-foreground)">
                      {formatCurrency(contract.value, contract.currency)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-(--color-muted-foreground)">Notice period</dt>
                    <dd className="font-semibold text-(--color-foreground)">
                      {contract.notice_period_days} days
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-(--color-muted-foreground)">Uplift</dt>
                    <dd className="font-semibold text-(--color-foreground)">
                      {contract.uplift ?? "—"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-(--color-muted-foreground)">Auto-renewal</dt>
                    <dd className="font-semibold text-(--color-foreground)">
                      {contract.auto_renewal ? "Yes" : "No"}
                    </dd>
                  </div>
                </dl>
              </div>

              <div className="rounded-sm border border-(--color-border) bg-(--color-surface-subtle) p-4">
                <h2 className="text-xs font-bold tracking-wider text-(--color-muted-foreground) uppercase">
                  Supplier &amp; Next action
                </h2>
                <dl className="mt-3 space-y-2.5 text-sm">
                  <div>
                    <dt className="text-xs text-(--color-muted-foreground)">Supplier</dt>
                    <dd className="font-semibold text-(--color-foreground)">
                      {contract.supplier.name} · {getCountryName(contract.supplier.country)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-(--color-muted-foreground)">Owner</dt>
                    <dd className="font-semibold text-(--color-foreground)">
                      {contract.owner.full_name} ({formatUserRole(contract.owner.role)})
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-(--color-muted-foreground)">Next action</dt>
                    <dd className="font-semibold text-(--color-foreground)">
                      {contract.next_action
                        ? `${contract.next_action.text}${contract.next_action.due_date ? ` (due ${formatDate(contract.next_action.due_date)})` : ""}`
                        : "No pending next action"}
                    </dd>
                  </div>
                  {contract.source_reference && (
                    <div>
                      <dt className="text-xs text-(--color-muted-foreground)">Source reference</dt>
                      <dd className="truncate font-mono text-xs text-(--color-foreground)">
                        {contract.source_reference}
                      </dd>
                    </div>
                  )}
                </dl>
              </div>
            </div>
          )}

          {activeTab === "documents" && (
            <div className="space-y-6">
              <section className="space-y-2">
                <h3 className="text-sm font-semibold text-(--color-foreground)">
                  Agreement
                </h3>
                {versionsQuery.isLoading ? (
                  <div className="space-y-2">
                    <div className="h-12 animate-pulse rounded-sm bg-(--color-muted)" />
                    <div className="h-12 animate-pulse rounded-sm bg-(--color-muted)" />
                  </div>
                ) : !versionsQuery.data || versionsQuery.data.length === 0 ? (
                  <p className="text-sm text-(--color-muted-foreground)">
                    No document versions uploaded yet.
                  </p>
                ) : (
                  <ul className="divide-y divide-(--color-border) rounded-sm border border-(--color-border)">
                    {versionsQuery.data.map((ver) => (
                      <li
                        key={ver.id}
                        className="flex flex-wrap items-center justify-between gap-3 px-4 py-3"
                      >
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <FileText
                              className="h-4 w-4 text-(--color-accent-text)"
                              aria-hidden="true"
                            />
                            <span className="font-semibold text-(--color-foreground)">
                              v{ver.version_no} · {ver.file_name}
                            </span>
                            <span className="rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-2 py-0.5 text-[11px] font-semibold">
                              {ver.version_status}
                            </span>
                            {ver.is_signed && (
                              <span className="rounded-sm border border-(--color-success-border) bg-(--color-success-bg) px-2 py-0.5 text-[11px] font-semibold text-(--color-success-fg)">
                                Signed
                              </span>
                            )}
                            {ver.extraction_status && (
                              <ExtractionStatusBadge
                                status={ver.extraction_status}
                                error={ver.extraction_error}
                                compact
                              />
                            )}
                          </div>
                          <p className="mt-1 text-xs text-(--color-muted-foreground)">
                            Uploaded by {ver.uploaded_by.full_name} on{" "}
                            {formatDate(ver.uploaded_at)}
                            {ver.note ? ` — ${ver.note}` : ""}
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() => onViewSource(ver.id)}
                          className={SECONDARY_BUTTON_CLASS}
                        >
                          <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                          View document
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </section>

              <ManagedDocumentsTable
                title="Attachments"
                ownerType="CONTRACT"
                contractId={contract.id}
                documents={attachmentsQuery.data?.items ?? []}
                isLoading={attachmentsQuery.isLoading}
                canWrite={
                  currentUser.role === "PROCUREMENT" ||
                  currentUser.role === "ADMIN" ||
                  contract.owner.id === currentUser.id
                }
                canArchive={
                  currentUser.role === "PROCUREMENT" ||
                  currentUser.role === "ADMIN"
                }
                scrollMode="bounded"
                addLabel="Add attachment"
                emptyMessage="No contract attachments uploaded yet."
                onRefresh={() => {
                  void attachmentsQuery.refetch();
                }}
              />
              {attachmentsQuery.data && attachmentsQuery.data.total > 0 && (
                <PaginationBar
                  page={attachmentsQuery.data.page}
                  pageSize={attachmentsQuery.data.size}
                  total={attachmentsQuery.data.total}
                  itemLabel="attachments"
                  isFetching={attachmentsQuery.isFetching}
                  onPageChange={setAttachmentsPage}
                  onPageSizeChange={(nextSize) => {
                    setAttachmentsPageSize(nextSize);
                    setAttachmentsPage(1);
                  }}
                />
              )}
            </div>
          )}

          {activeTab === "reviews" && (
            <ReviewCyclePanel
              contract={contract}
              currentUser={currentUser}
              readiness={readiness}
              submittingCycle={submittingCycle}
              onOpenCycle={onOpenCycle}
              onManageSteps={onManageSteps}
              onSubmitCycle={onSubmitCycle}
              onResubmitCycle={onResubmitCycle}
              onOpenReviewScreen={onOpenReviewScreen}
              onDelegateStep={onDelegateStep}
              onRecordRenewalOutcome={onRecordRenewalOutcome}
              onRecordNoticeProof={onRecordNoticeProof}
            />
          )}

          {activeTab === "amendments" && (
            <div>
              {amendmentsQuery.isLoading ? (
                <div className="h-24 animate-pulse rounded-sm bg-(--color-muted)" />
              ) : !amendmentsQuery.data || amendmentsQuery.data.length === 0 ? (
                <div className="flex flex-col items-center justify-center py-8 text-center">
                  <History
                    className="mb-2 h-8 w-8 text-(--color-muted-foreground)"
                    aria-hidden="true"
                  />
                  <p className="text-sm font-semibold text-(--color-foreground)">
                    No amendments yet
                  </p>
                  <p className="mt-1 text-xs text-(--color-muted-foreground)">
                    Approved amendment cycles will appear here with changed terms and approvers.
                  </p>
                </div>
              ) : (
                <ul className="space-y-3">
                  {amendmentsQuery.data.map((am) => (
                    <li
                      key={am.cycle_id}
                      className="rounded-sm border border-(--color-border) bg-(--color-surface-subtle) p-4"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-sm font-semibold text-(--color-foreground)">
                          {am.approved_at ? formatDate(am.approved_at) : "Approved"}
                          {am.version_no ? ` · v${am.version_no}` : ""}
                        </span>
                        <span className="text-xs text-(--color-muted-foreground)">
                          Requested by {am.requested_by.full_name}
                        </span>
                      </div>
                      {am.change_summary && (
                        <p className="mt-1 text-xs text-(--color-foreground)">
                          {am.change_summary}
                        </p>
                      )}
                      {am.changed_fields.length > 0 && (
                        <ul className="mt-2 space-y-1 text-xs">
                          {am.changed_fields.map((cf) => (
                            <li key={cf.field} className="flex items-center gap-1.5">
                              <span className="font-semibold text-(--color-foreground)">
                                {cf.field}:
                              </span>
                              {cf.from && (
                                <>
                                  <span className="text-(--color-muted-foreground) line-through">
                                    {cf.from}
                                  </span>
                                  <ArrowRight className="h-3 w-3" aria-hidden="true" />
                                </>
                              )}
                              <span className="font-medium text-(--color-accent-text)">
                                {cf.to ?? "—"}
                              </span>
                            </li>
                          ))}
                        </ul>
                      )}
                      {am.approvers.length > 0 && (
                        <p className="mt-2 text-[11px] text-(--color-muted-foreground)">
                          Approved by:{" "}
                          {am.approvers
                            .map((a) => `${a.user.full_name} (${formatUserRole(a.role as UserRole)})`)
                            .join(", ")}
                        </p>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          {activeTab === "activity" && (
            <ActivityFeed
              events={activityQuery.data}
              isLoading={activityQuery.isLoading}
            />
          )}
        </div>
      </div>
    </div>
  );
}

import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeft,
  Ban,
  Building2,
  CheckCircle2,
  ExternalLink,
  Mail,
  ShieldAlert,
  ShieldCheck,
  User as UserIcon,
} from "lucide-react";
import { useEffect, useState } from "react";
import {
  ApiError,
  type ActivityEvent,
  type DocumentListItem,
  type PaginatedResponse,
  type SupplierOverview,
  type SupplierRisk,
  type SupplierStatus,
  changeSupplierStatus,
  createIdempotencyKey,
  fetchDocuments,
  fetchSupplierActivity,
  fetchSupplierOverview,
  updateSupplier,
  withRequestConcurrency,
} from "../api";
import { ModalShell } from "../components/common/ModalShell";
import { PaginationBar } from "../components/common/PaginationBar";
import { ActivityFeed } from "../components/contracts/ActivityFeed";
import { ManagedDocumentsTable } from "../components/documents/ManagedDocumentsTable";
import { isStaleVersionError } from "../utils/concurrency";
import { getCountryName } from "../utils/countries";
import {
  formatContractStatus,
  formatCurrency,
  formatDate,
} from "../utils/format";

interface SupplierPageProps {
  supplierId: string;
  canWrite: boolean;
  onBack: () => void;
  onOpenContract: (contractId: string) => void;
}

const STATUS_BADGE_MAP: Record<SupplierStatus, string> = {
  ONBOARDING:
    "border-(--color-info-border) bg-(--color-info-bg) text-(--color-info-fg)",
  ACTIVE:
    "border-(--color-success-border) bg-(--color-success-bg) text-(--color-success-fg)",
  BLOCKED:
    "border-(--color-danger-border) bg-(--color-danger-bg) text-(--color-danger-fg)",
  INACTIVE:
    "border-(--color-border) bg-(--color-muted) text-(--color-muted-foreground)",
};

const RISK_BADGE_MAP: Record<SupplierRisk, string> = {
  LOW: "border-(--color-success-border) bg-(--color-success-bg) text-(--color-success-fg)",
  MEDIUM:
    "border-(--color-warning-border) bg-(--color-warning-bg) text-(--color-warning-fg)",
  HIGH: "border-(--color-danger-border) bg-(--color-danger-bg) text-(--color-danger-fg)",
};

type LifecycleModalAction =
  | { kind: "status"; target: SupplierStatus; title: string; requireReason: boolean }
  | { kind: "risk" };

export function SupplierPage({
  supplierId,
  canWrite,
  onBack,
  onOpenContract,
}: SupplierPageProps) {
  const queryClient = useQueryClient();
  const [modalAction, setModalAction] = useState<LifecycleModalAction | null>(
    null,
  );
  const [reasonInput, setReasonInput] = useState("");
  const [riskRatingInput, setRiskRatingInput] = useState<SupplierRisk>("LOW");
  const [riskNoteInput, setRiskNoteInput] = useState("");
  const [modalError, setModalError] = useState<string | null>(null);
  const [idempotencyKey, setIdempotencyKey] = useState(() =>
    createIdempotencyKey(),
  );
  const [activeTab, setActiveTab] = useState<"overview" | "documents">(() =>
    window.location.hash === "#documents" ? "documents" : "overview",
  );
  const [supplierDocsPage, setSupplierDocsPage] = useState(1);
  const [supplierDocsPageSize, setSupplierDocsPageSize] = useState(25);

  useEffect(() => {
    setSupplierDocsPage(1);
  }, [supplierId]);

  const supplierDocsQuery = useQuery<PaginatedResponse<DocumentListItem>, ApiError>({
    queryKey: ["supplierDocuments", supplierId, supplierDocsPage, supplierDocsPageSize],
    queryFn: () =>
      fetchDocuments({
        owner_type: "SUPPLIER",
        supplier_id: supplierId,
        page: supplierDocsPage,
        size: supplierDocsPageSize,
      }),
    placeholderData: keepPreviousData,
    enabled: activeTab === "documents",
  });

  const overviewQuery = useQuery<SupplierOverview, ApiError>({
    queryKey: ["supplierOverview", supplierId],
    queryFn: () => fetchSupplierOverview(supplierId),
  });

  const activityQuery = useQuery<PaginatedResponse<ActivityEvent>, ApiError>({
    queryKey: ["supplierActivity", supplierId],
    queryFn: () => fetchSupplierActivity(supplierId, 1, 25),
    enabled: Boolean(overviewQuery.data),
  });

  const statusMutation = useMutation({
    mutationFn: (vars: {
      target: SupplierStatus;
      reason: string | null;
      version: number | undefined;
    }) =>
      withRequestConcurrency(
        { ifMatch: vars.version, idempotencyKey },
        () =>
          changeSupplierStatus(supplierId, {
            status: vars.target,
            reason: vars.reason,
          }),
      ),
    onSuccess: () => {
      setModalAction(null);
      setModalError(null);
      void queryClient.invalidateQueries({
        queryKey: ["supplierOverview", supplierId],
      });
      void queryClient.invalidateQueries({
        queryKey: ["supplierActivity", supplierId],
      });
      void queryClient.invalidateQueries({ queryKey: ["suppliers"] });
    },
    onError: (err: unknown) => {
      if (isStaleVersionError(err)) {
        void queryClient.invalidateQueries({
          queryKey: ["supplierOverview", supplierId],
        });
      }
      if (err instanceof ApiError) {
        const details = err.details as { live_contract_refs?: string[] } | undefined;
        if (
          err.code === "SUPPLIER_HAS_LIVE_CONTRACTS" &&
          details?.live_contract_refs?.length
        ) {
          setModalError(
            `${err.message} Live contracts: ${details.live_contract_refs.join(", ")}`,
          );
        } else {
          setModalError(err.message);
        }
      } else {
        setModalError("Unable to update supplier status.");
      }
    },
  });

  const riskMutation = useMutation({
    mutationFn: (vars: {
      risk_rating: SupplierRisk;
      risk_note: string | null;
      version: number | undefined;
    }) =>
      withRequestConcurrency(
        { ifMatch: vars.version, idempotencyKey },
        () =>
          updateSupplier(supplierId, {
            risk_rating: vars.risk_rating,
            risk_note: vars.risk_note,
          }),
      ),
    onSuccess: () => {
      setModalAction(null);
      setModalError(null);
      void queryClient.invalidateQueries({
        queryKey: ["supplierOverview", supplierId],
      });
      void queryClient.invalidateQueries({
        queryKey: ["supplierActivity", supplierId],
      });
      void queryClient.invalidateQueries({ queryKey: ["suppliers"] });
    },
    onError: (err: unknown) => {
      if (isStaleVersionError(err)) {
        void queryClient.invalidateQueries({
          queryKey: ["supplierOverview", supplierId],
        });
      }
      setModalError(
        err instanceof ApiError
          ? err.message
          : "Unable to update supplier risk rating.",
      );
    },
  });

  if (overviewQuery.isLoading) {
    return (
      <div className="mx-auto flex w-full max-w-6xl flex-col gap-4">
        <div className="h-8 w-40 animate-pulse rounded-sm bg-(--color-muted)" />
        <div className="h-32 animate-pulse rounded-md bg-(--color-muted)" />
        <div className="h-48 animate-pulse rounded-md bg-(--color-muted)" />
      </div>
    );
  }

  if (overviewQuery.error?.status === 404) {
    return (
      <section
        aria-label="Supplier not found"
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
          This supplier record does not exist.
        </p>
        <button
          type="button"
          onClick={onBack}
          className="mt-5 inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-sm border border-(--color-border) bg-(--color-card) px-4 text-xs font-semibold text-(--color-foreground)"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back to suppliers
        </button>
      </section>
    );
  }

  if (overviewQuery.isError || !overviewQuery.data) {
    return (
      <section className="mx-auto flex w-full max-w-2xl flex-col items-center justify-center rounded-md border border-(--color-border) bg-(--color-card) p-10 text-center">
        <p className="text-sm font-medium text-(--color-destructive)">
          Unable to load supplier overview.
        </p>
        <button
          type="button"
          onClick={onBack}
          className="mt-4 inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-sm border border-(--color-border) bg-(--color-card) px-4 text-xs font-semibold text-(--color-foreground)"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back to suppliers
        </button>
      </section>
    );
  }

  const { supplier, contracts, totals } = overviewQuery.data;

  function openStatusModal(
    target: SupplierStatus,
    title: string,
    requireReason: boolean,
  ) {
    setReasonInput("");
    setModalError(null);
    setIdempotencyKey(createIdempotencyKey());
    setModalAction({ kind: "status", target, title, requireReason });
  }

  function openRiskModal() {
    setRiskRatingInput(supplier.risk_rating ?? "LOW");
    setRiskNoteInput(supplier.risk_note ?? "");
    setModalError(null);
    setIdempotencyKey(createIdempotencyKey());
    setModalAction({ kind: "risk" });
  }

  function handleModalSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!modalAction) return;
    if (modalAction.kind === "status") {
      const trimmed = reasonInput.trim();
      if (modalAction.requireReason && trimmed.length < 10) {
        setModalError("Please enter a reason of at least 10 characters.");
        return;
      }
      statusMutation.mutate({
        target: modalAction.target,
        reason: trimmed || null,
        version: supplier.version,
      });
    } else {
      riskMutation.mutate({
        risk_rating: riskRatingInput,
        risk_note: riskNoteInput.trim() || null,
        version: supplier.version,
      });
    }
  }

  return (
    <div className="mx-auto flex w-full max-w-6xl flex-col gap-5 pb-8">
      <div>
        <button
          type="button"
          onClick={onBack}
          className="inline-flex cursor-pointer items-center gap-1.5 text-xs font-semibold text-(--color-muted-foreground) hover:text-(--color-foreground) focus-visible:outline-2 focus-visible:outline-(--color-ring)"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
          Back to suppliers
        </button>
      </div>

      {/* Header */}
      <section className="rounded-md border border-(--color-border) bg-(--color-card) p-5 md:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs font-bold tracking-wider text-(--color-accent-text)">
                {supplier.supplier_code}
              </span>
              <span
                title={supplier.status_reason ?? undefined}
                className={`inline-flex items-center rounded-sm border px-2 py-0.5 text-[11px] font-semibold ${STATUS_BADGE_MAP[supplier.status]}`}
              >
                {supplier.status}
              </span>
              {supplier.erp_verified ? (
                <span className="inline-flex items-center gap-1 rounded-sm border border-(--color-success-border) bg-(--color-success-bg) px-2 py-0.5 text-[11px] font-semibold text-(--color-success-fg)">
                  <ShieldCheck className="h-3 w-3" aria-hidden="true" />
                  ERP Verified
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) px-2 py-0.5 text-[11px] font-semibold text-(--color-warning-fg)">
                  <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                  Unverified
                </span>
              )}
              {supplier.risk_rating && (
                <span
                  title={supplier.risk_note ?? undefined}
                  className={`inline-flex items-center rounded-sm border px-2 py-0.5 text-[11px] font-semibold ${RISK_BADGE_MAP[supplier.risk_rating]}`}
                >
                  Risk: {supplier.risk_rating}
                </span>
              )}
              {overviewQuery.data?.compliance_expired && (
                <span className="inline-flex items-center gap-1 rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-2 py-0.5 text-[11px] font-semibold text-(--color-danger-fg)">
                  <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                  Compliance expired
                </span>
              )}
            </div>
            <h1 className="mt-1.5 flex items-center gap-2 text-xl font-bold text-(--color-foreground)">
              <Building2 className="h-5 w-5 text-(--color-primary)" aria-hidden="true" />
              {supplier.name}
            </h1>
            {supplier.status_reason && (
              <p className="mt-1 text-xs text-(--color-muted-foreground)">
                Status reason: {supplier.status_reason}
              </p>
            )}
          </div>

          {canWrite && (
            <div className="flex flex-wrap items-center gap-2">
              {supplier.status === "ONBOARDING" && (
                <button
                  type="button"
                  onClick={() =>
                    openStatusModal("ACTIVE", "Approve supplier", false)
                  }
                  className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-sm bg-(--color-accent) px-3.5 text-xs font-semibold text-(--color-on-accent) hover:opacity-95 focus-visible:outline-2 focus-visible:outline-(--color-ring)"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                  Approve supplier
                </button>
              )}
              {supplier.status === "ACTIVE" && (
                <>
                  <button
                    type="button"
                    onClick={() =>
                      openStatusModal("BLOCKED", "Block supplier", true)
                    }
                    className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-3.5 text-xs font-semibold text-(--color-danger-fg) hover:opacity-90 focus-visible:outline-2 focus-visible:outline-(--color-ring)"
                  >
                    <Ban className="h-3.5 w-3.5" aria-hidden="true" />
                    Block
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      openStatusModal("INACTIVE", "Deactivate supplier", true)
                    }
                    className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-sm border border-(--color-border) bg-(--color-card) px-3.5 text-xs font-semibold text-(--color-foreground) hover:bg-(--color-surface-subtle) focus-visible:outline-2 focus-visible:outline-(--color-ring)"
                  >
                    Deactivate
                  </button>
                </>
              )}
              {supplier.status === "BLOCKED" && (
                <button
                  type="button"
                  onClick={() =>
                    openStatusModal("ACTIVE", "Unblock supplier", true)
                  }
                  className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-sm bg-(--color-accent) px-3.5 text-xs font-semibold text-(--color-on-accent) hover:opacity-95 focus-visible:outline-2 focus-visible:outline-(--color-ring)"
                >
                  Unblock
                </button>
              )}
              {supplier.status === "INACTIVE" && (
                <button
                  type="button"
                  onClick={() =>
                    openStatusModal("ACTIVE", "Reactivate supplier", false)
                  }
                  className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-sm bg-(--color-accent) px-3.5 text-xs font-semibold text-(--color-on-accent) hover:opacity-95 focus-visible:outline-2 focus-visible:outline-(--color-ring)"
                >
                  Reactivate
                </button>
              )}
              <button
                type="button"
                onClick={openRiskModal}
                className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-sm border border-(--color-border) bg-(--color-card) px-3.5 text-xs font-semibold text-(--color-foreground) hover:bg-(--color-surface-subtle) focus-visible:outline-2 focus-visible:outline-(--color-ring)"
              >
                Set risk
              </button>
            </div>
          )}
        </div>
      </section>

      {/* Tabs */}
      <div
        role="tablist"
        aria-label="Supplier sections"
        className="flex gap-1 border-b border-(--color-border)"
      >
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "overview"}
          onClick={() => {
            setActiveTab("overview");
            window.history.replaceState(null, "", window.location.pathname);
          }}
          className={`cursor-pointer border-b-2 px-4 py-2 text-sm font-semibold transition-colors ${
            activeTab === "overview"
              ? "border-(--color-accent) text-(--color-foreground)"
              : "border-transparent text-(--color-muted-foreground) hover:text-(--color-foreground)"
          }`}
        >
          Overview
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "documents"}
          onClick={() => {
            setActiveTab("documents");
            window.history.replaceState(null, "", `${window.location.pathname}#documents`);
          }}
          className={`cursor-pointer border-b-2 px-4 py-2 text-sm font-semibold transition-colors ${
            activeTab === "documents"
              ? "border-(--color-accent) text-(--color-foreground)"
              : "border-transparent text-(--color-muted-foreground) hover:text-(--color-foreground)"
          }`}
        >
          Documents
        </button>
      </div>

      {activeTab === "documents" ? (
        <section className="rounded-md border border-(--color-border) bg-(--color-card) p-5">
          <ManagedDocumentsTable
            title="Supplier compliance & documents"
            ownerType="SUPPLIER"
            supplierId={supplierId}
            documents={supplierDocsQuery.data?.items ?? []}
            isLoading={supplierDocsQuery.isLoading}
            canWrite={canWrite}
            canArchive={canWrite}
            showExpiry
            scrollMode="bounded"
            addLabel="Add document"
            emptyMessage="No supplier documents uploaded yet."
            onRefresh={() => {
              void supplierDocsQuery.refetch();
              void queryClient.invalidateQueries({ queryKey: ["supplierOverview", supplierId] });
            }}
          />
          {supplierDocsQuery.data && supplierDocsQuery.data.total > 0 && (
            <PaginationBar
              page={supplierDocsQuery.data.page}
              pageSize={supplierDocsQuery.data.size}
              total={supplierDocsQuery.data.total}
              itemLabel="documents"
              isFetching={supplierDocsQuery.isFetching}
              onPageChange={setSupplierDocsPage}
              onPageSizeChange={(nextSize) => {
                setSupplierDocsPageSize(nextSize);
                setSupplierDocsPage(1);
              }}
            />
          )}
        </section>
      ) : (
      <>
      {/* KPI row */}
      <section
        aria-label="Supplier metrics"
        className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5"
      >
        <KpiCard
          label="Visible contracts"
          value={String(totals.visible_contract_count)}
        />
        <KpiCard
          label="Active value"
          value={
            totals.value_by_currency.length === 0
              ? "—"
              : totals.value_by_currency
                  .map((v) => formatCurrency(Number(v.total), v.currency))
                  .join(" · ")
          }
        />
        <KpiCard
          label="Next notice deadline"
          value={
            totals.next_notice_deadline
              ? formatDate(totals.next_notice_deadline)
              : "—"
          }
        />
        <KpiCard
          label="Renewals due ≤ 90d"
          value={String(totals.renewals_due_90d)}
        />
        <KpiCard
          label="Open reviews"
          value={String(totals.open_review_cycles)}
        />
      </section>

      <div className="grid gap-5 lg:grid-cols-3">
        {/* Contracts table */}
        <section className="rounded-md border border-(--color-border) bg-(--color-card) lg:col-span-2">
          <div className="border-b border-(--color-border) px-4 py-3 text-xs font-bold tracking-wider text-(--color-muted-foreground) uppercase">
            Contracts ({contracts.length})
          </div>
          {contracts.length === 0 ? (
            <p className="p-6 text-sm text-(--color-muted-foreground)">
              No visible contracts for this supplier.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead className="bg-(--color-surface-subtle) text-[11px] font-bold tracking-wider text-(--color-muted-foreground) uppercase">
                  <tr className="border-b border-(--color-border)">
                    <th className="px-4 py-2.5">Ref</th>
                    <th className="px-4 py-2.5">Title</th>
                    <th className="px-4 py-2.5">Status</th>
                    <th className="px-4 py-2.5">Notice deadline</th>
                    <th className="px-4 py-2.5 text-right">Open</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-(--color-border)">
                  {contracts.map((c) => (
                    <tr
                      key={c.id}
                      onClick={() => onOpenContract(c.id)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") onOpenContract(c.id);
                      }}
                      tabIndex={0}
                      className="cursor-pointer hover:bg-(--color-surface-subtle) focus-visible:outline-2 focus-visible:outline-(--color-ring)"
                    >
                      <td className="px-4 py-2.5 font-mono font-semibold text-(--color-accent-text)">
                        {c.contract_ref}
                      </td>
                      <td className="px-4 py-2.5 font-medium text-(--color-foreground)">
                        {c.title}
                      </td>
                      <td className="px-4 py-2.5">
                        {formatContractStatus(c.status, c.bucket === "EXPIRED")}
                      </td>
                      <td className="px-4 py-2.5 text-(--color-muted-foreground)">
                        {formatDate(c.notice_deadline)}
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        <ExternalLink
                          className="inline h-3.5 w-3.5 text-(--color-muted-foreground)"
                          aria-hidden="true"
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {/* Profile & Contact */}
        <div className="flex flex-col gap-5">
          <section className="rounded-md border border-(--color-border) bg-(--color-card) p-4">
            <h2 className="text-xs font-bold tracking-wider text-(--color-muted-foreground) uppercase">
              Profile &amp; Contact
            </h2>
            <dl className="mt-3 space-y-2.5 text-xs">
              <div>
                <dt className="text-(--color-muted-foreground)">Country</dt>
                <dd className="font-semibold text-(--color-foreground)">
                  {getCountryName(supplier.country)}
                </dd>
              </div>
              <div>
                <dt className="text-(--color-muted-foreground)">Category</dt>
                <dd className="font-semibold text-(--color-foreground)">
                  {supplier.category}
                </dd>
              </div>
              <div>
                <dt className="text-(--color-muted-foreground)">ERP Reference</dt>
                <dd className="font-mono font-semibold text-(--color-foreground)">
                  {supplier.erp_reference ?? "Unverified (manual entry)"}
                </dd>
              </div>
              <div>
                <dt className="text-(--color-muted-foreground)">Primary Contact</dt>
                <dd className="flex items-center gap-1.5 font-semibold text-(--color-foreground)">
                  <UserIcon className="h-3.5 w-3.5 text-(--color-muted-foreground)" aria-hidden="true" />
                  {supplier.contact_name ?? "—"}
                </dd>
              </div>
              {supplier.contact_email && (
                <div>
                  <dt className="text-(--color-muted-foreground)">Email</dt>
                  <dd className="flex items-center gap-1.5 font-semibold text-(--color-foreground)">
                    <Mail className="h-3.5 w-3.5 text-(--color-muted-foreground)" aria-hidden="true" />
                    {supplier.contact_email}
                  </dd>
                </div>
              )}
              {supplier.risk_note && (
                <div>
                  <dt className="text-(--color-muted-foreground)">Risk Note</dt>
                  <dd className="font-medium text-(--color-foreground)">
                    {supplier.risk_note}
                  </dd>
                </div>
              )}
            </dl>
          </section>

          <ActivityFeed
            events={activityQuery.data?.items}
            isLoading={activityQuery.isLoading}
          />
        </div>
      </div>
      </>
      )}

      {/* Lifecycle / Risk Modal */}
      {modalAction && (
        <ModalShell
          title={
            modalAction.kind === "status"
              ? modalAction.title
              : "Set supplier risk rating"
          }
          onClose={() => setModalAction(null)}
        >
          <form onSubmit={handleModalSubmit} className="space-y-4">
            {modalError && (
              <div
                role="alert"
                className="rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-3 py-2 text-xs text-(--color-danger-fg)"
              >
                {modalError}
              </div>
            )}

            {modalAction.kind === "status" ? (
              <div>
                <label
                  htmlFor="supplier-status-reason"
                  className="mb-1 block text-xs font-semibold text-(--color-foreground)"
                >
                  Reason {modalAction.requireReason ? "(required, min 10 chars)" : "(optional)"}
                </label>
                <textarea
                  id="supplier-status-reason"
                  rows={3}
                  value={reasonInput}
                  onChange={(e) => setReasonInput(e.target.value)}
                  maxLength={300}
                  required={modalAction.requireReason}
                  placeholder="Provide a clear reason for audit trail..."
                  className="w-full rounded-sm border border-(--color-border) bg-(--color-card) p-2.5 text-xs text-(--color-foreground) focus-visible:outline-2 focus-visible:outline-(--color-ring)"
                />
              </div>
            ) : (
              <>
                <div>
                  <label
                    htmlFor="supplier-risk-select"
                    className="mb-1 block text-xs font-semibold text-(--color-foreground)"
                  >
                    Risk rating
                  </label>
                  <select
                    id="supplier-risk-select"
                    value={riskRatingInput}
                    onChange={(e) =>
                      setRiskRatingInput(e.target.value as SupplierRisk)
                    }
                    className="h-9 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 text-xs text-(--color-foreground)"
                  >
                    <option value="LOW">LOW</option>
                    <option value="MEDIUM">MEDIUM</option>
                    <option value="HIGH">HIGH</option>
                  </select>
                </div>
                <div>
                  <label
                    htmlFor="supplier-risk-note"
                    className="mb-1 block text-xs font-semibold text-(--color-foreground)"
                  >
                    Note (optional)
                  </label>
                  <textarea
                    id="supplier-risk-note"
                    rows={3}
                    value={riskNoteInput}
                    onChange={(e) => setRiskNoteInput(e.target.value)}
                    maxLength={300}
                    placeholder="Optional risk context..."
                    className="w-full rounded-sm border border-(--color-border) bg-(--color-card) p-2.5 text-xs text-(--color-foreground)"
                  />
                </div>
              </>
            )}

            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setModalAction(null)}
                className="h-9 cursor-pointer rounded-sm border border-(--color-border) bg-(--color-card) px-3.5 text-xs font-semibold text-(--color-foreground)"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={statusMutation.isPending || riskMutation.isPending}
                className="h-9 cursor-pointer rounded-sm bg-(--color-accent) px-4 text-xs font-semibold text-(--color-on-accent) disabled:opacity-50"
              >
                Confirm
              </button>
            </div>
          </form>
        </ModalShell>
      )}
    </div>
  );
}

function KpiCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md border border-(--color-border) bg-(--color-card) p-4">
      <p className="text-[11px] font-bold tracking-wider text-(--color-muted-foreground) uppercase">
        {label}
      </p>
      <p className="mt-1 text-base font-bold text-(--color-foreground)">
        {value}
      </p>
    </div>
  );
}

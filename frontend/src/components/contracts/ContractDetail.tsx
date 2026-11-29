import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ExternalLink,
  FileText,
  ListChecks,
  Lock,
  Pencil,
  Send,
  SquarePen,
  Upload,
} from "lucide-react";
import type { ReactNode } from "react";
import type { ContractDetail as ContractDetailModel } from "../../api";
import { getCountryName } from "../../utils/countries";
import {
  formatContractCategory,
  formatContractStatus,
  formatContractType,
  formatCurrency,
  formatDate,
  formatUserRole,
} from "../../utils/format";

interface ContractDetailProps {
  contract: ContractDetailModel | undefined;
  isLoading: boolean;
  isError: boolean;
  isNotFound: boolean;
  hasAnyContracts: boolean;
  onViewSource: (versionId: string) => void;
  /** Shown only when provided (Procurement / Admin). */
  onEdit?: () => void;
  /** Shown only when provided and the contract is not SIGNED / ACTIVE / TERMINATED (unless an open renewal is active). */
  onUploadVersion?: () => void;
  /** Allows uploading a new draft version on SIGNED / ACTIVE contracts while a renewal is open. */
  allowUploadDuringRenewal?: boolean;
  /** Shown only when provided on DRAFT contracts to transition to IN_REVIEW. */
  onSubmitForReview?: () => void;
  submittingForReview?: boolean;
  /** Shown only when provided and the contract still needs a document or approvers. */
  onContinueSetup?: () => void;
  /** Whether the current user's role can perform contract/renewal reviews. */
  showReviewButton?: boolean;
  /** Opens the Review panel when the user has a pending review. */
  onReview?: () => void;
  /** Reason shown when the Review button is disabled. */
  reviewDisabledReason?: string;
  /** Optional renewal section rendered below the action bar. */
  renewalSection?: ReactNode;
}

const UPLOAD_BLOCKED_STATUSES = ["SIGNED", "ACTIVE", "TERMINATED"];
const SECONDARY_BUTTON_CLASS =
  "inline-flex h-9.5 cursor-pointer items-center gap-2 rounded-sm border border-(--color-border) bg-(--color-card) px-4 text-sm font-semibold text-(--color-foreground) hover:bg-(--color-surface-subtle) focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)";

export function ContractDetail({
  contract,
  isLoading,
  isError,
  isNotFound,
  hasAnyContracts,
  onViewSource,
  onEdit,
  onUploadVersion,
  allowUploadDuringRenewal = false,
  onSubmitForReview,
  submittingForReview = false,
  onContinueSetup,
  showReviewButton = false,
  onReview,
  reviewDisabledReason,
  renewalSection,
}: ContractDetailProps) {
  if (isLoading) {
    return (
      <section
        aria-label="Contract detail"
        className="flex flex-col gap-4 rounded-md border border-(--color-border) bg-(--color-card) p-6"
      >
        <div className="h-7 w-2/3 animate-pulse rounded-sm bg-(--color-muted)" />
        <div className="grid grid-cols-2 gap-3">
          <div className="h-20 animate-pulse rounded-sm bg-(--color-muted)" />
          <div className="h-20 animate-pulse rounded-sm bg-(--color-muted)" />
          <div className="h-20 animate-pulse rounded-sm bg-(--color-muted)" />
          <div className="h-20 animate-pulse rounded-sm bg-(--color-muted)" />
        </div>
      </section>
    );
  }

  if (isNotFound) {
    return (
      <section
        aria-label="Contract detail"
        className="flex items-center justify-center rounded-md border border-(--color-border) bg-(--color-card) p-6 text-center"
      >
        <div>
          <h2 className="text-base font-semibold text-(--color-foreground)">
            Contract not found
          </h2>
          <p className="mt-1 text-sm text-(--color-muted-foreground)">
            This contract does not exist or is not visible to your account.
          </p>
        </div>
      </section>
    );
  }

  if (isError) {
    return (
      <section
        aria-label="Contract detail"
        className="flex items-center justify-center rounded-md border border-(--color-border) bg-(--color-card) p-6 text-center"
      >
        <p className="text-sm font-medium text-(--color-destructive)">
          Unable to load contract details.
        </p>
      </section>
    );
  }

  if (!contract) {
    return (
      <section
        aria-label="Contract detail"
        className="flex items-center justify-center rounded-md border border-(--color-border) bg-(--color-card) p-6 text-center"
      >
        <p className="text-sm text-(--color-muted-foreground)">
          {hasAnyContracts
            ? "Select a contract from the list to view details."
            : "No contract selected."}
        </p>
      </section>
    );
  }

  const formattedValue = formatCurrency(contract.value, contract.currency);
  const noticePassed = !contract.is_expired && contract.days_to_notice < 0;
  const currentVersion = contract.current_version;

  return (
    <section
      aria-label="Contract detail"
      className="flex min-h-0 flex-col overflow-y-auto rounded-md border border-(--color-border) bg-(--color-card) p-6"
    >
      <div className="flex flex-wrap items-start gap-3">
        <div className="min-w-0 flex-1">
          <h2 className="text-xl font-bold tracking-tight text-(--color-foreground)">
            {contract.title}
          </h2>
          <p className="mt-1 text-xs text-(--color-muted-foreground)">
            {contract.contract_ref} ·{" "}
            {formatContractType(contract.contract_type)} ·{" "}
            {formatContractCategory(contract.category)} · Supplier{" "}
            {contract.supplier.supplier_code} (
            {getCountryName(contract.supplier.country)})
            {formattedValue ? ` · ${formattedValue}` : ""}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {contract.confidential && (
            <span className="inline-flex items-center gap-1.5 rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) px-3 py-1 text-xs font-semibold text-(--color-warning-fg)">
              <Lock className="h-3.5 w-3.5" aria-hidden="true" />
              Confidential
            </span>
          )}
          {currentVersion ? (
            contract.current_version_is_approved ? (
              <span className="inline-flex items-center gap-1.5 rounded-sm border border-(--color-success-border) bg-(--color-success-bg) px-3 py-1 text-xs font-semibold text-(--color-success-fg)">
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />v
                {currentVersion.version_no} · Approved version
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) px-3 py-1 text-xs font-semibold text-(--color-warning-fg)">
                <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />v
                {currentVersion.version_no} · Draft – not approved
              </span>
            )
          ) : (
            <span className="inline-flex items-center rounded-sm border border-(--color-border) bg-(--color-muted) px-3 py-1 text-xs font-semibold text-(--color-muted-foreground)">
              No document uploaded
            </span>
          )}
        </div>
      </div>

      <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="rounded-sm border border-(--color-border) px-3.5 py-3">
          <div className="text-[11px] font-medium uppercase tracking-wider text-(--color-muted-foreground)">
            Owner
          </div>
          <div className="mt-1 text-sm font-semibold text-(--color-foreground)">
            {contract.owner.full_name}
          </div>
          <div className="mt-0.5 text-xs text-(--color-muted-foreground)">
            {contract.owner.department || formatUserRole(contract.owner.role)}
          </div>
        </div>

        <div className="rounded-sm border border-(--color-border) px-3.5 py-3">
          <div className="text-[11px] font-medium uppercase tracking-wider text-(--color-muted-foreground)">
            Status
          </div>
          <div className="mt-1 text-sm font-semibold text-(--color-foreground)">
            {formatContractStatus(contract.status, contract.is_expired)}
          </div>
          <div className="mt-0.5 text-xs text-(--color-muted-foreground)">
            {contract.approvals.length > 0
              ? `${contract.approvals.length} approver(s) assigned`
              : contract.status === "SIGNED" || contract.status === "ACTIVE" || contract.status === "TERMINATED"
                ? "No pre-signing approvers recorded"
                : "No approvers assigned"}
          </div>
        </div>

        <div
          className={`rounded-sm border px-3.5 py-3 ${
            noticePassed
              ? "border-(--color-danger-border) bg-(--color-danger-bg)"
              : "border-(--color-border)"
          }`}
        >
          <div className="text-[11px] font-medium uppercase tracking-wider text-(--color-muted-foreground)">
            Notice deadline
          </div>
          <div
            className={`mt-1 text-sm font-semibold ${
              noticePassed ? "text-(--color-danger-fg)" : "text-(--color-foreground)"
            }`}
          >
            {formatDate(contract.notice_deadline)}
          </div>
          <div
            className={`mt-0.5 text-xs ${
              noticePassed ? "font-semibold text-(--color-danger-fg)" : "text-(--color-muted-foreground)"
            }`}
          >
            {contract.is_expired
              ? `Expired · ${contract.notice_period_days}-day notice period`
              : noticePassed
                ? `Notice deadline passed ${Math.abs(contract.days_to_notice)} days ago`
                : `${contract.days_to_notice} days left · ${contract.notice_period_days}-day notice period`}
          </div>
        </div>

        <div className="rounded-sm border border-(--color-border) px-3.5 py-3">
          <div className="text-[11px] font-medium uppercase tracking-wider text-(--color-muted-foreground)">
            Expiry
          </div>
          <div className="mt-1 text-sm font-semibold text-(--color-foreground)">
            {formatDate(contract.expiry_date)}
          </div>
          <div className="mt-0.5 text-xs text-(--color-muted-foreground)">
            Started {formatDate(contract.start_date)}
          </div>
        </div>
      </div>

      {contract.next_action ? (
        <div className="mt-4 flex items-center gap-3 rounded-sm border border-(--color-info-border) bg-(--color-info-bg) px-4 py-3.5">
          <ArrowRight
            className="h-5 w-5 shrink-0 text-(--color-info-fg)"
            aria-hidden="true"
          />
          <div className="min-w-0">
            <div className="text-[11px] font-bold tracking-widest text-(--color-info-fg) uppercase">
              Next action
            </div>
            <div className="mt-0.5 text-sm font-semibold text-(--color-foreground)">
              {contract.next_action.text}
            </div>
            <div className="mt-0.5 text-xs text-(--color-muted-foreground)">
              {contract.next_action.owner
                ? `${contract.next_action.owner.full_name}${
                    contract.next_action.owner.department
                      ? ` (${contract.next_action.owner.department})`
                      : ""
                  }`
                : "Unassigned"}
              {contract.next_action.due_date
                ? ` · due ${formatDate(contract.next_action.due_date)}`
                : ""}
            </div>
          </div>
        </div>
      ) : (
        <div className="mt-4 flex items-center gap-2.5 rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) px-4 py-3 text-sm font-medium text-(--color-warning-fg)">
          <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>Next action: not set</span>
        </div>
      )}

      <div className="mt-auto flex flex-wrap items-center gap-3 pt-6">
        <button
          type="button"
          disabled={!currentVersion}
          title={currentVersion ? "Open source document" : "No document uploaded"}
          onClick={() => {
            if (currentVersion) onViewSource(currentVersion.id);
          }}
          className="inline-flex h-9.5 cursor-pointer items-center gap-2 rounded-sm bg-(--color-primary) px-4 text-sm font-semibold text-(--color-on-primary) transition hover:opacity-90 disabled:cursor-not-allowed disabled:bg-(--color-muted) disabled:text-(--color-muted-foreground) focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
        >
          <FileText className="h-4 w-4" aria-hidden="true" />
          View source
        </button>

        {onContinueSetup && contract.setup_incomplete && (
          <button
            type="button"
            onClick={onContinueSetup}
            className="inline-flex h-9.5 cursor-pointer items-center gap-2 rounded-sm border border-(--color-info-border) bg-(--color-info-bg) px-4 text-sm font-semibold text-(--color-info-fg) hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
          >
            <ListChecks className="h-4 w-4" aria-hidden="true" />
            Continue setup
          </button>
        )}

        {onSubmitForReview && contract.status === "DRAFT" && (
          <button
            type="button"
            disabled={
              submittingForReview ||
              !contract.current_version ||
              contract.approvals.length === 0
            }
            title={
              !contract.current_version || contract.approvals.length === 0
                ? "Upload a document and assign at least one approver before submitting"
                : "Submit contract for review"
            }
            onClick={onSubmitForReview}
            className="inline-flex h-9.5 cursor-pointer items-center gap-2 rounded-sm bg-(--color-accent) px-4 text-sm font-semibold text-(--color-on-accent) hover:opacity-90 disabled:cursor-not-allowed disabled:bg-(--color-muted) disabled:text-(--color-muted-foreground) focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
          >
            <Send className="h-4 w-4" aria-hidden="true" />
            {submittingForReview ? "Submitting..." : "Submit for review"}
          </button>
        )}

        {onUploadVersion &&
          (!UPLOAD_BLOCKED_STATUSES.includes(contract.status) ||
            (allowUploadDuringRenewal && contract.status !== "TERMINATED")) && (
            <button type="button" onClick={onUploadVersion} className={SECONDARY_BUTTON_CLASS}>
              <Upload className="h-4 w-4" aria-hidden="true" />
              Upload new version
            </button>
          )}

        {onEdit && (
          <button type="button" onClick={onEdit} className={SECONDARY_BUTTON_CLASS}>
            <SquarePen className="h-4 w-4" aria-hidden="true" />
            Edit
          </button>
        )}

        {showReviewButton && (
          <button
            type="button"
            disabled={!onReview}
            aria-disabled={!onReview}
            title={!onReview ? reviewDisabledReason ?? "No pending review assigned to you" : undefined}
            onClick={onReview}
            className="inline-flex h-9.5 cursor-pointer items-center gap-2 rounded-sm border border-(--color-border) bg-(--color-card) px-4 text-sm font-semibold text-(--color-foreground) hover:bg-(--color-surface-subtle) disabled:cursor-not-allowed disabled:bg-(--color-muted) disabled:text-(--color-muted-foreground) focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
          >
            <Pencil className="h-4 w-4" aria-hidden="true" />
            Review contract
          </button>
        )}
      </div>

      {contract.source_reference && contract.source_reference.startsWith("https://") && (
        <p className="mt-3 text-[11px] text-(--color-muted-foreground)">
          <a
            href={contract.source_reference}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 underline hover:text-(--color-foreground)"
            title={contract.source_reference}
          >
            Legacy SharePoint folder
            <ExternalLink className="h-3 w-3" aria-hidden="true" />
            <span className="sr-only">(opens in a new tab)</span>
          </a>{" "}
          – reference only. The controlled copy is the document under View source.
        </p>
      )}

      {renewalSection}
    </section>
  );
}

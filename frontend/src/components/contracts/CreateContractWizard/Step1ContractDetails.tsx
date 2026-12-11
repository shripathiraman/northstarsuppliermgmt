import { Plus } from "lucide-react";
import type { FormEvent } from "react";
import type { ContractStatus, DuplicateCandidate } from "../../../api";
import { formatDate } from "../../../utils/format";
import { FieldError } from "../../common/FieldError";
import {
  SearchableSelect,
  type SearchableSelectInvalidReason,
  type SearchableSelectOption,
} from "../../common/SearchableSelect";
import {
  ContractDetailsForm,
  type ContractFormErrors,
  type ContractFormField,
  type ContractFormValues,
} from "../ContractDetailsForm";
import { CONTRACT_STATUS_OPTIONS } from "./types";

export interface Step1ContractDetailsProps {
  values: ContractFormValues;
  errors: ContractFormErrors;
  onChange: <K extends ContractFormField>(field: K, value: ContractFormValues[K]) => void;
  onBlurField: (field: ContractFormField) => void;
  onClearError: (field: ContractFormField) => void;
  onInvalidSelect: (
    field: "owner_user_id" | "contract_type" | "category" | "next_action_owner_id",
    reason: SearchableSelectInvalidReason,
    raw: string,
  ) => void;
  supplierId: string;
  supplierError: string | null;
  supplierOptions: SearchableSelectOption[];
  onSupplierChange: (id: string) => void;
  onClearSupplierError: () => void;
  onInvalidSupplier: (reason: SearchableSelectInvalidReason) => void;
  onOpenNewSupplier: () => void;
  status: ContractStatus | "";
  statusError: string | null;
  onStatusChange: (status: ContractStatus | "") => void;
  onClearStatusError: () => void;
  onInvalidStatus: (reason: SearchableSelectInvalidReason) => void;
  ownerOptions: SearchableSelectOption[];
  nextActionOwnerOptions: SearchableSelectOption[];
  canSetConfidential: boolean;
  noticeCalc: {
    deadline: string | null;
    error: string | null;
    dateRangeError: string | null;
  };
  duplicateCandidates: DuplicateCandidate[];
  duplicateAcknowledged: boolean;
  onDuplicateAcknowledgedChange: (checked: boolean) => void;
  step1Error: string | null;
  step1Submitting: boolean;
  isUpdatingExisting: boolean;
  onSubmit: (e: FormEvent<HTMLFormElement>) => void;
  onCancel: () => void;
}

export function Step1ContractDetails({
  values,
  errors,
  onChange,
  onBlurField,
  onClearError,
  onInvalidSelect,
  supplierId,
  supplierError,
  supplierOptions,
  onSupplierChange,
  onClearSupplierError,
  onInvalidSupplier,
  onOpenNewSupplier,
  status,
  statusError,
  onStatusChange,
  onClearStatusError,
  onInvalidStatus,
  ownerOptions,
  nextActionOwnerOptions,
  canSetConfidential,
  noticeCalc,
  duplicateCandidates,
  duplicateAcknowledged,
  onDuplicateAcknowledgedChange,
  step1Error,
  step1Submitting,
  isUpdatingExisting,
  onSubmit,
  onCancel,
}: Step1ContractDetailsProps) {
  const supplierSlot = (
    <div>
      <div className="flex items-center justify-between">
        <label
          htmlFor="c-supplier"
          className="block text-xs font-semibold text-(--color-foreground)"
        >
          Supplier (active) *
        </label>
        <button
          type="button"
          onClick={onOpenNewSupplier}
          className="inline-flex cursor-pointer items-center gap-1 text-xs font-semibold text-(--color-accent-text) hover:underline"
        >
          <Plus className="h-3 w-3" aria-hidden="true" />
          New supplier
        </button>
      </div>
      <SearchableSelect
        id="c-supplier"
        value={supplierId}
        options={supplierOptions}
        onChange={onSupplierChange}
        placeholder="Select active supplier..."
        listboxLabel="Active suppliers"
        emptyMessage="No matching suppliers found."
        error={supplierError}
        errorId="c-supplier-error"
        required
        clearError={onClearSupplierError}
        onInvalid={onInvalidSupplier}
      />
      <FieldError id="c-supplier-error" message={supplierError} />
    </div>
  );

  const statusSlot = (
    <div>
      <label
        htmlFor="c-status"
        className="block text-xs font-semibold text-(--color-foreground)"
      >
        Initial status
      </label>
      <SearchableSelect
        id="c-status"
        value={status}
        options={CONTRACT_STATUS_OPTIONS}
        onChange={(val) => onStatusChange(val as ContractStatus | "")}
        placeholder="Select initial status..."
        listboxLabel="Initial statuses"
        emptyMessage="No matching statuses found."
        error={statusError}
        errorId="c-status-error"
        required
        clearError={onClearStatusError}
        onInvalid={onInvalidStatus}
      />
      <FieldError id="c-status-error" message={statusError} />
    </div>
  );

  const noticePreviewSlot = (
    <div>
      <span className="block text-xs font-semibold text-(--color-foreground)">
        Notice deadline (auto-calculated)
      </span>
      <div
        className={`mt-1 flex min-h-9.5 items-center rounded-sm border px-3 py-1.5 text-xs ${
          noticeCalc.error
            ? "border-(--color-danger-border) bg-(--color-danger-bg) text-(--color-danger-fg)"
            : noticeCalc.deadline
              ? "border-(--color-info-border) bg-(--color-info-bg) text-(--color-foreground)"
              : "border-(--color-border) bg-(--color-surface-subtle) text-(--color-muted-foreground)"
        }`}
      >
        {noticeCalc.error ? (
          <span className="font-medium">{noticeCalc.error}</span>
        ) : noticeCalc.deadline ? (
          <span>
            <strong className="text-sm font-semibold text-(--color-primary)">
              {formatDate(noticeCalc.deadline)}
            </strong>{" "}
            <span className="text-(--color-muted-foreground)">
              · Last day to give notice ({values.notice_period_days} days before expiry)
            </span>
          </span>
        ) : !values.start_date && !values.expiry_date ? (
          <span>
            Calculated as{" "}
            <strong className="font-semibold text-(--color-foreground)">
              Expiry date − Notice days
            </strong>{" "}
            once start &amp; expiry dates are set.
          </span>
        ) : !values.start_date ? (
          <span>
            Select a{" "}
            <strong className="font-semibold text-(--color-foreground)">Start date</strong> to
            validate the notice deadline (Expiry − Notice days).
          </span>
        ) : !values.expiry_date ? (
          <span>
            Select an{" "}
            <strong className="font-semibold text-(--color-foreground)">Expiry date</strong> to
            calculate (Expiry − Notice days).
          </span>
        ) : (
          <span>
            Enter{" "}
            <strong className="font-semibold text-(--color-foreground)">
              Notice period (days)
            </strong>{" "}
            to calculate (Expiry − Notice days).
          </span>
        )}
      </div>
    </div>
  );

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-5 p-6">
      {step1Error && (
        <div
          role="alert"
          className="rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-4 py-2.5 text-xs font-medium text-(--color-danger-fg)"
        >
          {step1Error}
        </div>
      )}

      <ContractDetailsForm
        idPrefix="c"
        values={values}
        errors={errors}
        onChange={onChange}
        onBlurField={onBlurField}
        onClearError={onClearError}
        onInvalidSelect={onInvalidSelect}
        ownerOptions={ownerOptions}
        nextOwnerOptions={nextActionOwnerOptions}
        categoryRequired
        categoryHint="Pre-filled from the supplier when it matches; you can change it."
        sourceReferenceHint="Optional link to the old SharePoint folder. The controlled copy is the document you upload in the next step."
        showConfidential={canSetConfidential}
        confidentialVariant="card"
        valueLabel="Contract value (optional)"
        currencyLabel="Currency (ISO 4217)"
        supplierSlot={supplierSlot}
        statusSlot={statusSlot}
        noticePreviewSlot={noticePreviewSlot}
        nextActionHeading="Next Action (optional)"
      />

      {duplicateCandidates.length > 0 && (
        <div
          role="status"
          aria-live="polite"
          className="rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) px-4 py-3 text-xs text-(--color-warning-fg)"
        >
          <p className="font-semibold">
            Possible duplicate: this supplier already has{" "}
            {duplicateCandidates.length === 1
              ? "an open contract"
              : `${duplicateCandidates.length} open contracts`}{" "}
            of the same type or with a similar title.
          </p>
          <ul className="mt-1.5 list-disc space-y-0.5 pl-5">
            {duplicateCandidates.map((d) => (
              <li key={d.id}>
                {d.contract_ref} · {d.title} · expires {formatDate(d.expiry_date)}
              </li>
            ))}
          </ul>
          <label className="mt-2 flex cursor-pointer items-start gap-2 font-semibold">
            <input
              type="checkbox"
              checked={duplicateAcknowledged}
              onChange={(e) => onDuplicateAcknowledgedChange(e.target.checked)}
              className="mt-0.5 h-4 w-4 cursor-pointer accent-(--color-accent)"
            />
            This is not a duplicate – continue (your confirmation is recorded in the audit)
          </label>
        </div>
      )}

      <div className="flex justify-end gap-3 border-t border-(--color-border) pt-4">
        <button
          type="button"
          onClick={onCancel}
          className="h-9.5 cursor-pointer rounded-sm border border-(--color-border) bg-(--color-card) px-4 text-xs font-semibold text-(--color-muted-foreground) hover:bg-(--color-surface-subtle) hover:text-(--color-foreground)"
        >
          Cancel
        </button>
        <button
          type="submit"
          disabled={step1Submitting}
          className="h-9.5 cursor-pointer rounded-sm bg-(--color-primary) px-5 text-xs font-semibold text-(--color-on-primary) transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {step1Submitting
            ? isUpdatingExisting
              ? "Saving changes..."
              : "Creating contract..."
            : isUpdatingExisting
              ? "Save changes & Continue to Document"
              : "Save & Continue to Document"}
        </button>
      </div>
    </form>
  );
}

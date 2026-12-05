import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Lock } from "lucide-react";
import { useMemo, useRef, useState, type FormEvent } from "react";
import {
  fetchUserLookup,
  updateContract,
  withRequestConcurrency,
  type ContractDetail,
  type ContractUpdateRequest,
} from "../../api";
import { isStaleVersionError, useStableIdempotencyKey } from "../../utils/concurrency";
import { formatApiError, formatUserRole } from "../../utils/format";
import { ModalShell } from "../common/ModalShell";
import { type SearchableSelectOption } from "../common/SearchableSelect";
import {
  ContractDetailsForm,
  validateContractForm,
  type ContractFormErrors,
  type ContractFormField,
  type ContractFormValues,
} from "./ContractDetailsForm";
import {
  LOCKED_AFTER_APPROVAL_STATUSES,
  REVIEW_RESET_FIELDS,
} from "./CreateContractWizard/types";

interface EditContractModalProps {
  contract: ContractDetail;
  isAdmin: boolean;
  onClose: () => void;
  onSaved: (updated: ContractDetail) => void;
  onReload: () => void;
}

/** Fields that cannot change once the contract is approved (decision A). */
const AMENDMENT_ONLY_FIELDS: readonly ContractFormField[] = [
  "start_date",
  "expiry_date",
  "notice_period_days",
  "value",
  "currency",
  "uplift",
  "auto_renewal",
];

function initialValues(c: ContractDetail): ContractFormValues {
  return {
    title: c.title,
    owner_user_id: c.owner.id,
    contract_type: c.contract_type,
    category: c.category ?? "",
    start_date: c.start_date,
    effective_date: c.effective_date ?? "",
    expiry_date: c.expiry_date,
    notice_period_days: String(c.notice_period_days),
    value: c.value !== null && c.value !== undefined ? String(c.value) : "",
    currency: c.currency ?? "",
    uplift: c.uplift ?? "",
    auto_renewal: Boolean(c.auto_renewal),
    next_action_text: c.next_action?.text ?? "",
    next_action_owner_id: c.next_action?.owner?.id ?? "",
    next_action_due: c.next_action?.due_date ?? "",
    source_reference: c.source_reference ?? "",
    confidential: Boolean(c.confidential),
  };
}

/** Convert one form field to the value the API expects (empty optional text → null). */
function toApiValue(field: ContractFormField, values: ContractFormValues): unknown {
  const raw = values[field];
  switch (field) {
    case "confidential":
    case "auto_renewal":
      return raw;
    case "notice_period_days":
      return Number(raw);
    case "value":
      return String(raw).trim() === "" ? null : Number(raw);
    case "currency":
      return String(raw).trim() === "" ? null : String(raw).trim().toUpperCase();
    case "title":
      return String(raw).trim();
    case "uplift":
    case "effective_date":
    case "next_action_text":
    case "next_action_owner_id":
    case "next_action_due":
    case "source_reference":
      return String(raw).trim() === "" ? null : String(raw).trim();
    default:
      return raw;
  }
}

export function buildContractChanges(
  initial: ContractFormValues,
  current: ContractFormValues,
): ContractUpdateRequest {
  const changes: Record<string, unknown> = {};
  (Object.keys(current) as ContractFormField[]).forEach((field) => {
    const before = toApiValue(field, initial);
    const after = toApiValue(field, current);
    if (before !== after) changes[field] = after;
  });
  // Category can be changed but never cleared.
  if (changes.category === "" || changes.category === null) delete changes.category;
  return changes as ContractUpdateRequest;
}

export function EditContractModal({
  contract,
  isAdmin,
  onClose,
  onSaved,
  onReload,
}: EditContractModalProps) {
  const initial = useMemo(() => initialValues(contract), [contract]);
  const [values, setValues] = useState<ContractFormValues>(initial);
  const [errors, setErrors] = useState<ContractFormErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [isStale, setIsStale] = useState(false);
  const [confirmReset, setConfirmReset] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const submittingRef = useRef(false);
  const idempotency = useStableIdempotencyKey();

  const isLocked = (LOCKED_AFTER_APPROVAL_STATUSES as readonly string[]).includes(contract.status);
  const confidentialLocked = initial.confidential && !isAdmin;
  const completedReviews = (contract.current_cycle?.steps ?? []).filter(
    (s) => s.status === "APPROVED" || s.status === "RETURNED",
  ).length;

  const usersQuery = useQuery({ queryKey: ["users"], queryFn: () => fetchUserLookup() });
  const userOptions = useMemo<SearchableSelectOption[]>(
    () =>
      (usersQuery.data ?? []).map((u) => ({
        value: u.id,
        label: `${u.full_name} (${formatUserRole(u.role)})`,
        searchText: `${u.full_name} ${u.role} ${u.department ?? ""}`,
      })),
    [usersQuery.data],
  );
  const nextOwnerOptions = useMemo<SearchableSelectOption[]>(
    () => [{ value: "", label: "None" }, ...userOptions],
    [userOptions],
  );

  function setField<K extends ContractFormField>(field: K, value: ContractFormValues[K]) {
    setValues((prev) => ({ ...prev, [field]: value }));
    setErrors((prev) => ({ ...prev, [field]: undefined }));
    setConfirmReset(false);
    if (formError) setFormError(null);
  }

  const changes = buildContractChanges(initial, values);
  const changedFields = Object.keys(changes);
  const willResetReviews =
    !isLocked &&
    completedReviews > 0 &&
    changedFields.some((f) => (REVIEW_RESET_FIELDS as readonly string[]).includes(f));

  async function save() {
    if (submittingRef.current) return;
    submittingRef.current = true;
    setSubmitting(true);
    setFormError(null);
    try {
      const key = idempotency.getKeyFor({ id: contract.id, version: contract.version, changes });
      const updated = await withRequestConcurrency(
        { idempotencyKey: key, ifMatch: contract.version ?? null },
        () => updateContract(contract.id, changes),
      );
      idempotency.clearKey();
      onSaved(updated);
    } catch (err: unknown) {
      if (isStaleVersionError(err)) {
        setIsStale(true);
        setFormError("This contract was changed by someone else. Reload to see the latest version.");
      } else {
        setFormError(formatApiError(err, "Failed to save the contract."));
      }
      setConfirmReset(false);
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  }

  function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const nextErrors = validateContractForm(values, {
      requireCategory: false,
      validateValueAndCurrency: true,
    });
    setErrors(nextErrors);
    if (Object.values(nextErrors).some(Boolean)) return;
    if (changedFields.length === 0) {
      setFormError("No changes to save.");
      return;
    }
    if (willResetReviews && !confirmReset) {
      setConfirmReset(true);
      return;
    }
    void save();
  }

  return (
    <ModalShell title={`Edit contract · ${contract.contract_ref}`} onClose={onClose} widthClass="max-w-3xl">
      <form onSubmit={handleSubmit} noValidate className="space-y-5 p-5">
        {isLocked && (
          <div className="flex items-start gap-2 rounded-sm border border-(--color-info-border) bg-(--color-info-bg) px-4 py-3 text-xs text-(--color-foreground)">
            <Lock className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            This contract is approved. Dates, notice period and commercial terms change through an
            amendment; the other details can still be edited.
          </div>
        )}

        {formError && (
          <div
            role="alert"
            className="flex flex-wrap items-center gap-3 rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-4 py-2.5 text-xs font-medium text-(--color-danger-fg)"
          >
            <span>{formError}</span>
            {isStale && (
              <button
                type="button"
                onClick={onReload}
                className="cursor-pointer rounded-sm border border-(--color-danger-border) bg-(--color-card) px-2.5 py-1 font-semibold"
              >
                Reload
              </button>
            )}
          </div>
        )}

        <ContractDetailsForm
          idPrefix="edit"
          values={values}
          errors={errors}
          onChange={setField}
          ownerOptions={userOptions}
          nextOwnerOptions={nextOwnerOptions}
          disabledFields={isLocked ? AMENDMENT_ONLY_FIELDS : []}
          lockedHintFields={isLocked ? AMENDMENT_ONLY_FIELDS : []}
          showEffectiveDate
          confidentialLocked={confidentialLocked}
          confidentialVariant="inline"
        />

        {confirmReset && (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) px-4 py-3 text-xs text-(--color-warning-fg)"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>
              Saving resets {completedReviews} completed review{completedReviews === 1 ? "" : "s"} to
              Pending, because dates or commercial terms changed. Click “Confirm and save” to continue.
            </span>
          </div>
        )}

        <div className="flex justify-end gap-3 border-t border-(--color-border) pt-4">
          <button
            type="button"
            onClick={onClose}
            className="h-9.5 cursor-pointer rounded-sm border border-(--color-border) bg-(--color-card) px-4 text-xs font-semibold text-(--color-muted-foreground) hover:bg-(--color-surface-subtle) hover:text-(--color-foreground)"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={submitting}
            className="h-9.5 cursor-pointer rounded-sm bg-(--color-primary) px-5 text-xs font-semibold text-(--color-on-primary) transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {submitting ? "Saving..." : confirmReset ? "Confirm and save" : "Save changes"}
          </button>
        </div>
      </form>
    </ModalShell>
  );
}

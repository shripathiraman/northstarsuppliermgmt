import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Lock } from "lucide-react";
import { useMemo, useRef, useState, type FormEvent } from "react";
import {
  fetchUsers,
  updateContract,
  withRequestConcurrency,
  type ContractCategory,
  type ContractDetail,
  type ContractType,
  type ContractUpdateRequest,
} from "../../api";
import { isStaleVersionError, useStableIdempotencyKey } from "../../utils/concurrency";
import { formatApiError, formatUserRole } from "../../utils/format";
import { ModalShell } from "../common/ModalShell";
import { SearchableSelect, type SearchableSelectOption } from "../common/SearchableSelect";
import {
  CONTRACT_CATEGORY_OPTIONS,
  CONTRACT_TYPE_OPTIONS,
  LOCKED_AFTER_APPROVAL_STATUSES,
  REVIEW_RESET_FIELDS,
  validateSourceReference,
} from "./CreateContractWizard/types";

interface EditContractModalProps {
  contract: ContractDetail;
  isAdmin: boolean;
  onClose: () => void;
  onSaved: (updated: ContractDetail) => void;
  onReload: () => void;
}

interface FormValues {
  title: string;
  owner_user_id: string;
  contract_type: string;
  category: string;
  start_date: string;
  effective_date: string;
  expiry_date: string;
  notice_period_days: string;
  value: string;
  currency: string;
  next_action_text: string;
  next_action_owner_id: string;
  next_action_due: string;
  source_reference: string;
  confidential: boolean;
}

type FieldName = keyof FormValues;

/** Fields that cannot change once the contract is approved (decision A). */
const AMENDMENT_ONLY_FIELDS: readonly FieldName[] = [
  "start_date",
  "expiry_date",
  "notice_period_days",
  "value",
  "currency",
];

const INPUT_CLASS =
  "mt-1 h-9.5 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-3 text-sm text-(--color-foreground) focus:border-(--color-accent) focus:outline-2 focus:outline-(--color-ring) disabled:cursor-not-allowed disabled:bg-(--color-muted) disabled:text-(--color-muted-foreground)";
const LABEL_CLASS = "block text-xs font-semibold text-(--color-foreground)";

function initialValues(c: ContractDetail): FormValues {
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
    next_action_text: c.next_action?.text ?? "",
    next_action_owner_id: c.next_action?.owner?.id ?? "",
    next_action_due: c.next_action?.due_date ?? "",
    source_reference: c.source_reference ?? "",
    confidential: Boolean(c.confidential),
  };
}

/** Convert one form field to the value the API expects (empty optional text → null). */
function toApiValue(field: FieldName, values: FormValues): unknown {
  const raw = values[field];
  switch (field) {
    case "confidential":
      return raw;
    case "notice_period_days":
      return Number(raw);
    case "value":
      return String(raw).trim() === "" ? null : Number(raw);
    case "currency":
      return String(raw).trim() === "" ? null : String(raw).trim().toUpperCase();
    case "title":
      return String(raw).trim();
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
  initial: FormValues,
  current: FormValues,
): ContractUpdateRequest {
  const changes: Record<string, unknown> = {};
  (Object.keys(current) as FieldName[]).forEach((field) => {
    const before = toApiValue(field, initial);
    const after = toApiValue(field, current);
    if (before !== after) changes[field] = after;
  });
  // Category can be changed but never cleared.
  if (changes.category === "" || changes.category === null) delete changes.category;
  return changes as ContractUpdateRequest;
}

function validate(values: FormValues): Partial<Record<FieldName, string>> {
  const errors: Partial<Record<FieldName, string>> = {};
  if (values.title.trim().length < 3) errors.title = "Contract title must be at least 3 characters.";
  if (!values.owner_user_id) errors.owner_user_id = "Please select a contract owner.";
  if (!values.contract_type) errors.contract_type = "Please select a contract type.";
  if (!values.start_date) errors.start_date = "Start date is required.";
  if (!values.expiry_date) errors.expiry_date = "Expiry date is required.";
  if (values.start_date && values.expiry_date && values.expiry_date <= values.start_date) {
    errors.expiry_date = "Expiry date must be after start date.";
  }
  const notice = Number(values.notice_period_days);
  if (values.notice_period_days.trim() === "" || !Number.isInteger(notice) || notice < 0 || notice > 730) {
    errors.notice_period_days = "Notice period must be between 0 and 730 days.";
  }
  if (values.value.trim() !== "" && (!Number.isFinite(Number(values.value)) || Number(values.value) < 0)) {
    errors.value = "Value must be a positive number.";
  }
  if (values.currency.trim() !== "" && !/^[A-Za-z]{3}$/.test(values.currency.trim())) {
    errors.currency = "Currency must be a 3-letter code such as EUR.";
  }
  const sourceErr = validateSourceReference(values.source_reference);
  if (sourceErr) errors.source_reference = sourceErr;
  return errors;
}

export function EditContractModal({
  contract,
  isAdmin,
  onClose,
  onSaved,
  onReload,
}: EditContractModalProps) {
  const initial = useMemo(() => initialValues(contract), [contract]);
  const [values, setValues] = useState<FormValues>(initial);
  const [errors, setErrors] = useState<Partial<Record<FieldName, string>>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [isStale, setIsStale] = useState(false);
  const [confirmReset, setConfirmReset] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const submittingRef = useRef(false);
  const idempotency = useStableIdempotencyKey();

  const isLocked = (LOCKED_AFTER_APPROVAL_STATUSES as readonly string[]).includes(contract.status);
  const confidentialLocked = initial.confidential && !isAdmin;
  const completedReviews = contract.approvals.filter(
    (a) => a.status === "DONE" || a.status === "RETURNED",
  ).length;

  const usersQuery = useQuery({ queryKey: ["users"], queryFn: () => fetchUsers() });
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

  function setField<K extends FieldName>(field: K, value: FormValues[K]) {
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
    const nextErrors = validate(values);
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

  function fieldError(field: FieldName) {
    const msg = errors[field];
    return msg ? (
      <p id={`edit-${field}-error`} role="alert" className="mt-1 text-xs font-medium text-(--color-destructive)">
        {msg}
      </p>
    ) : null;
  }

  function lockedHint(field: FieldName) {
    return isLocked && AMENDMENT_ONLY_FIELDS.includes(field) ? (
      <p className="mt-1 inline-flex items-center gap-1 text-xs text-(--color-muted-foreground)">
        <Lock className="h-3 w-3" aria-hidden="true" />
        Approved – change through an amendment
      </p>
    ) : null;
  }

  function textInput(field: FieldName, label: string, type = "text", extra: { maxLength?: number; placeholder?: string } = {}) {
    const disabled = isLocked && AMENDMENT_ONLY_FIELDS.includes(field);
    return (
      <div>
        <label htmlFor={`edit-${field}`} className={LABEL_CLASS}>
          {label}
        </label>
        <input
          id={`edit-${field}`}
          type={type}
          value={String(values[field])}
          disabled={disabled}
          onChange={(e) => setField(field, e.target.value as never)}
          aria-invalid={Boolean(errors[field])}
          aria-describedby={errors[field] ? `edit-${field}-error` : undefined}
          className={INPUT_CLASS}
          {...extra}
        />
        {fieldError(field)}
        {lockedHint(field)}
      </div>
    );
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

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="sm:col-span-2">{textInput("title", "Contract title *", "text", { maxLength: 200 })}</div>

          <div>
            <label htmlFor="edit-owner" className={LABEL_CLASS}>
              Contract owner *
            </label>
            <SearchableSelect
              id="edit-owner"
              value={values.owner_user_id}
              options={userOptions}
              onChange={(v) => setField("owner_user_id", v)}
              listboxLabel="Contract owners"
              placeholder="Select contract owner..."
              emptyMessage="No matching users found."
              error={errors.owner_user_id}
              errorId="edit-owner_user_id-error"
              required
            />
            {fieldError("owner_user_id")}
          </div>

          <div>
            <label htmlFor="edit-type" className={LABEL_CLASS}>
              Contract type *
            </label>
            <SearchableSelect
              id="edit-type"
              value={values.contract_type}
              options={CONTRACT_TYPE_OPTIONS}
              onChange={(v) => setField("contract_type", v as ContractType)}
              listboxLabel="Contract types"
              placeholder="Select contract type..."
              required
            />
            {fieldError("contract_type")}
          </div>

          <div>
            <label htmlFor="edit-category" className={LABEL_CLASS}>
              Contract category
            </label>
            <SearchableSelect
              id="edit-category"
              value={values.category}
              options={CONTRACT_CATEGORY_OPTIONS}
              onChange={(v) => setField("category", v as ContractCategory)}
              listboxLabel="Contract categories"
              placeholder="Select contract category..."
            />
          </div>

          {textInput("start_date", "Start date *", "date")}
          {textInput("effective_date", "Effective date", "date")}
          {textInput("expiry_date", "Expiry date *", "date")}
          {textInput("notice_period_days", "Notice period (days) *", "number")}
          {textInput("value", "Contract value", "number")}
          {textInput("currency", "Currency", "text", { maxLength: 3, placeholder: "EUR" })}

          <div className="sm:col-span-2">{textInput("next_action_text", "Next action description", "text", { maxLength: 300 })}</div>

          <div>
            <label htmlFor="edit-next-owner" className={LABEL_CLASS}>
              Next action owner
            </label>
            <SearchableSelect
              id="edit-next-owner"
              value={values.next_action_owner_id}
              options={nextOwnerOptions}
              onChange={(v) => setField("next_action_owner_id", v)}
              listboxLabel="Next action owners"
              placeholder="None"
              allowEmpty
            />
          </div>
          {textInput("next_action_due", "Next action due", "date")}

          <div className="sm:col-span-2">
            {textInput("source_reference", "Legacy location (SharePoint, reference only)", "url", {
              maxLength: 500,
              placeholder: "https://northstar.sharepoint.com/sites/procurement/contracts/...",
            })}
          </div>

          <div className="sm:col-span-2">
            <div className="flex items-start gap-2">
              <input
                id="edit-confidential"
                type="checkbox"
                checked={values.confidential}
                disabled={confidentialLocked}
                onChange={(e) => setField("confidential", e.target.checked)}
                className="mt-0.5 h-4 w-4 cursor-pointer accent-(--color-primary) disabled:cursor-not-allowed"
              />
              <label htmlFor="edit-confidential" className={LABEL_CLASS}>
                Confidential
                <span className="block font-normal text-(--color-muted-foreground)">
                  {confidentialLocked
                    ? "Only an Admin can remove the confidential flag."
                    : "Only the owner, creator, assigned approvers and Admin can see confidential contracts."}
                </span>
              </label>
            </div>
          </div>
        </div>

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

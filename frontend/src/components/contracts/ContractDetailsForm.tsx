import { Lock } from "lucide-react";
import type { ReactNode } from "react";
import type { ContractCategory, ContractType } from "../../api";
import { CURRENCY_SELECT_OPTIONS, isValidIso4217Currency } from "../../utils/currencies";
import { getFieldInputClass, validateRequiredField } from "../../utils/validation";
import { FieldError } from "../common/FieldError";
import {
  SearchableSelect,
  type SearchableSelectInvalidReason,
  type SearchableSelectOption,
} from "../common/SearchableSelect";
import {
  CONTRACT_CATEGORY_OPTIONS,
  CONTRACT_TYPE_OPTIONS,
  validateSourceReference,
} from "./CreateContractWizard/types";

export interface ContractFormValues {
  title: string;
  owner_user_id: string;
  contract_type: ContractType | "";
  category: ContractCategory | "";
  start_date: string;
  effective_date: string;
  expiry_date: string;
  notice_period_days: string;
  value: string;
  currency: string;
  uplift: string;
  auto_renewal: boolean;
  next_action_text: string;
  next_action_owner_id: string;
  next_action_due: string;
  source_reference: string;
  confidential: boolean;
}

export type ContractFormField = keyof ContractFormValues;
export type ContractFormErrors = Partial<Record<ContractFormField, string>>;

export interface ValidateContractFormOptions {
  requireCategory?: boolean;
  validateValueAndCurrency?: boolean;
}

export function validateNoticePeriodDays(raw: string): string | null {
  const reqErr = validateRequiredField(raw, "Notice period (days)");
  if (reqErr) return reqErr;
  const days = Number(raw);
  if (!Number.isInteger(days) || days < 0 || days > 730) {
    return "Notice period must be between 0 and 730 days.";
  }
  return null;
}

/** Validate shared contract metadata fields across create and edit flows. */
export function validateContractForm(
  values: ContractFormValues,
  options: ValidateContractFormOptions = {},
): ContractFormErrors {
  const { requireCategory = false, validateValueAndCurrency = true } = options;
  const errors: ContractFormErrors = {};

  const titleErr = validateRequiredField(values.title, "Contract title", { minLength: 3 });
  if (titleErr) errors.title = titleErr;

  if (!values.owner_user_id) errors.owner_user_id = "Please select a contract owner.";
  if (!values.contract_type) errors.contract_type = "Please select a contract type.";
  if (requireCategory && !values.category) {
    errors.category = "Please select a contract category.";
  }

  const startErr = validateRequiredField(values.start_date, "Start date");
  if (startErr) errors.start_date = startErr;

  const expiryErr = validateRequiredField(values.expiry_date, "Expiry date");
  if (expiryErr) {
    errors.expiry_date = expiryErr;
  } else if (values.start_date && values.expiry_date <= values.start_date) {
    errors.expiry_date = "Expiry date must be after start date.";
  }

  const noticeErr = validateNoticePeriodDays(values.notice_period_days);
  if (noticeErr) errors.notice_period_days = noticeErr;

  if (validateValueAndCurrency) {
    if (
      values.value.trim() !== "" &&
      (!Number.isFinite(Number(values.value)) || Number(values.value) < 0)
    ) {
      errors.value = "Value must be a positive number.";
    }
    if (values.currency.trim() !== "" && !isValidIso4217Currency(values.currency)) {
      errors.currency = "Currency must be a valid ISO 4217 code (e.g. EUR, USD, GBP).";
    }
  }

  const sourceErr = validateSourceReference(values.source_reference);
  if (sourceErr) errors.source_reference = sourceErr;

  return errors;
}

export interface ContractDetailsFormProps {
  idPrefix: string;
  values: ContractFormValues;
  errors: ContractFormErrors;
  onChange: <K extends ContractFormField>(field: K, value: ContractFormValues[K]) => void;
  onBlurField?: (field: ContractFormField) => void;
  onClearError?: (field: ContractFormField) => void;
  onInvalidSelect?: (
    field: "owner_user_id" | "contract_type" | "category" | "next_action_owner_id",
    reason: SearchableSelectInvalidReason,
    raw: string,
  ) => void;
  ownerOptions: SearchableSelectOption[];
  nextOwnerOptions: SearchableSelectOption[];
  disabledFields?: readonly ContractFormField[];
  lockedHintFields?: readonly ContractFormField[];
  categoryRequired?: boolean;
  categoryHint?: string;
  sourceReferenceHint?: string;
  showConfidential?: boolean;
  confidentialLocked?: boolean;
  confidentialVariant?: "card" | "inline";
  showEffectiveDate?: boolean;
  valueLabel?: string;
  currencyLabel?: string;
  supplierSlot?: ReactNode;
  statusSlot?: ReactNode;
  noticePreviewSlot?: ReactNode;
  nextActionHeading?: string;
}

const LABEL_CLASS = "block text-xs font-semibold text-(--color-foreground)";

export function ContractDetailsForm({
  idPrefix,
  values,
  errors,
  onChange,
  onBlurField,
  onClearError,
  onInvalidSelect,
  ownerOptions,
  nextOwnerOptions,
  disabledFields = [],
  lockedHintFields = [],
  categoryRequired = false,
  categoryHint,
  sourceReferenceHint,
  showConfidential = true,
  confidentialLocked = false,
  confidentialVariant = "inline",
  showEffectiveDate = false,
  valueLabel = "Contract value",
  currencyLabel = "Currency",
  supplierSlot,
  statusSlot,
  noticePreviewSlot,
  nextActionHeading,
}: ContractDetailsFormProps) {
  const isDisabled = (field: ContractFormField) => disabledFields.includes(field);
  const showLockedHint = (field: ContractFormField) => lockedHintFields.includes(field);

  const fieldId = (name: string) => `${idPrefix}-${name}`;
  const errorId = (field: ContractFormField) => `${idPrefix}-${field}-error`;

  function renderLockedHint(field: ContractFormField) {
    if (!showLockedHint(field)) return null;
    return (
      <p className="mt-1 inline-flex items-center gap-1 text-xs text-(--color-muted-foreground)">
        <Lock className="h-3 w-3" aria-hidden="true" />
        Approved – change through an amendment
      </p>
    );
  }

  return (
    <>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div className="sm:col-span-2">
          <label htmlFor={fieldId("title")} className={LABEL_CLASS}>
            Contract title *
          </label>
          <input
            id={fieldId("title")}
            type="text"
            required
            minLength={3}
            maxLength={200}
            value={values.title}
            disabled={isDisabled("title")}
            aria-invalid={Boolean(errors.title)}
            aria-describedby={errors.title ? errorId("title") : undefined}
            onChange={(e) => onChange("title", e.target.value)}
            onBlur={() => onBlurField?.("title")}
            placeholder="Apex IT Services – Support Renewal"
            className={getFieldInputClass(Boolean(errors.title))}
          />
          <FieldError id={errorId("title")} message={errors.title ?? null} />
        </div>

        {supplierSlot}

        <div>
          <label htmlFor={fieldId("owner")} className={LABEL_CLASS}>
            Contract owner *
          </label>
          <SearchableSelect
            id={fieldId("owner")}
            value={values.owner_user_id}
            options={ownerOptions}
            onChange={(v) => onChange("owner_user_id", v)}
            placeholder="Select contract owner..."
            listboxLabel="Contract owners"
            emptyMessage="No matching users found."
            error={errors.owner_user_id}
            errorId={errorId("owner_user_id")}
            required
            clearError={onClearError ? () => onClearError("owner_user_id") : undefined}
            onInvalid={
              onInvalidSelect
                ? (reason, raw) => onInvalidSelect("owner_user_id", reason, raw)
                : undefined
            }
          />
          <FieldError id={errorId("owner_user_id")} message={errors.owner_user_id ?? null} />
        </div>

        <div>
          <label htmlFor={fieldId("type")} className={LABEL_CLASS}>
            Contract type *
          </label>
          <SearchableSelect
            id={fieldId("type")}
            value={values.contract_type}
            options={CONTRACT_TYPE_OPTIONS}
            onChange={(v) => onChange("contract_type", v as ContractType | "")}
            placeholder="Select contract type..."
            listboxLabel="Contract types"
            emptyMessage="No matching contract types found."
            error={errors.contract_type}
            errorId={errorId("contract_type")}
            required
            clearError={onClearError ? () => onClearError("contract_type") : undefined}
            onInvalid={
              onInvalidSelect
                ? (reason, raw) => onInvalidSelect("contract_type", reason, raw)
                : undefined
            }
          />
          <FieldError id={errorId("contract_type")} message={errors.contract_type ?? null} />
        </div>

        <div>
          <label htmlFor={fieldId("category")} className={LABEL_CLASS}>
            {categoryRequired ? "Contract category *" : "Contract category"}
          </label>
          <SearchableSelect
            id={fieldId("category")}
            value={values.category}
            options={CONTRACT_CATEGORY_OPTIONS}
            onChange={(v) => onChange("category", v as ContractCategory | "")}
            placeholder="Select contract category..."
            listboxLabel="Contract categories"
            emptyMessage="No matching categories found."
            error={errors.category}
            errorId={errorId("category")}
            required={categoryRequired}
            clearError={onClearError ? () => onClearError("category") : undefined}
            onInvalid={
              onInvalidSelect
                ? (reason, raw) => onInvalidSelect("category", reason, raw)
                : undefined
            }
          />
          {errors.category ? (
            <FieldError id={errorId("category")} message={errors.category} />
          ) : (
            categoryHint && (
              <p className="mt-1 text-xs text-(--color-muted-foreground)">{categoryHint}</p>
            )
          )}
        </div>

        {statusSlot}

        <div>
          <label htmlFor={fieldId("start")} className={LABEL_CLASS}>
            Start date *
          </label>
          <input
            id={fieldId("start")}
            type="date"
            required
            value={values.start_date}
            disabled={isDisabled("start_date")}
            aria-invalid={Boolean(errors.start_date)}
            aria-describedby={errors.start_date ? errorId("start_date") : undefined}
            onChange={(e) => onChange("start_date", e.target.value)}
            onBlur={() => onBlurField?.("start_date")}
            className={getFieldInputClass(Boolean(errors.start_date))}
          />
          <FieldError id={errorId("start_date")} message={errors.start_date ?? null} />
          {renderLockedHint("start_date")}
        </div>

        {showEffectiveDate && (
          <div>
            <label htmlFor={fieldId("effective_date")} className={LABEL_CLASS}>
              Effective date
            </label>
            <input
              id={fieldId("effective_date")}
              type="date"
              value={values.effective_date}
              disabled={isDisabled("effective_date")}
              aria-invalid={Boolean(errors.effective_date)}
              aria-describedby={errors.effective_date ? errorId("effective_date") : undefined}
              onChange={(e) => onChange("effective_date", e.target.value)}
              className={getFieldInputClass(Boolean(errors.effective_date))}
            />
            <FieldError id={errorId("effective_date")} message={errors.effective_date ?? null} />
          </div>
        )}

        <div>
          <label htmlFor={fieldId("expiry")} className={LABEL_CLASS}>
            Expiry date *
          </label>
          <input
            id={fieldId("expiry")}
            type="date"
            required
            value={values.expiry_date}
            disabled={isDisabled("expiry_date")}
            aria-invalid={Boolean(errors.expiry_date)}
            aria-describedby={errors.expiry_date ? errorId("expiry_date") : undefined}
            onChange={(e) => onChange("expiry_date", e.target.value)}
            onBlur={() => onBlurField?.("expiry_date")}
            className={getFieldInputClass(Boolean(errors.expiry_date))}
          />
          <FieldError id={errorId("expiry_date")} message={errors.expiry_date ?? null} />
          {renderLockedHint("expiry_date")}
        </div>

        <div>
          <label htmlFor={fieldId("notice")} className={LABEL_CLASS}>
            Notice period (days) *
          </label>
          <input
            id={fieldId("notice")}
            type="number"
            required
            min={0}
            max={730}
            value={values.notice_period_days}
            disabled={isDisabled("notice_period_days")}
            aria-invalid={Boolean(errors.notice_period_days)}
            aria-describedby={
              errors.notice_period_days ? errorId("notice_period_days") : undefined
            }
            onChange={(e) => onChange("notice_period_days", e.target.value)}
            onBlur={() => onBlurField?.("notice_period_days")}
            className={getFieldInputClass(Boolean(errors.notice_period_days))}
          />
          <FieldError
            id={errorId("notice_period_days")}
            message={errors.notice_period_days ?? null}
          />
          {renderLockedHint("notice_period_days")}
        </div>

        {noticePreviewSlot}

        <div>
          <label htmlFor={fieldId("value")} className={LABEL_CLASS}>
            {valueLabel}
          </label>
          <input
            id={fieldId("value")}
            type="number"
            min={0}
            step="0.01"
            value={values.value}
            disabled={isDisabled("value")}
            aria-invalid={Boolean(errors.value)}
            aria-describedby={errors.value ? errorId("value") : undefined}
            onChange={(e) => onChange("value", e.target.value)}
            placeholder="185000"
            className={getFieldInputClass(Boolean(errors.value))}
          />
          <FieldError id={errorId("value")} message={errors.value ?? null} />
          {renderLockedHint("value")}
        </div>

        <div>
          <label htmlFor={fieldId("currency")} className={LABEL_CLASS}>
            {currencyLabel}
          </label>
          {isDisabled("currency") ? (
            <input
              id={fieldId("currency")}
              type="text"
              value={values.currency}
              disabled
              className={getFieldInputClass(
                false,
                "mt-1 h-9.5 w-full rounded-sm border bg-(--color-card) px-3 text-sm uppercase text-(--color-foreground) disabled:cursor-not-allowed disabled:bg-(--color-muted) disabled:text-(--color-muted-foreground)",
              )}
            />
          ) : (
            <SearchableSelect
              id={fieldId("currency")}
              value={values.currency}
              options={CURRENCY_SELECT_OPTIONS}
              error={errors.currency}
              onChange={(val) => onChange("currency", val)}
              placeholder="Select currency (e.g. EUR)..."
              listboxLabel="ISO 4217 currencies"
              emptyMessage="No matching currency code."
              allowEmpty
            />
          )}
          <FieldError id={errorId("currency")} message={errors.currency ?? null} />
          {renderLockedHint("currency")}
        </div>

        <div>
          <label htmlFor={fieldId("uplift")} className={LABEL_CLASS}>
            Uplift / indexation (optional)
          </label>
          <input
            id={fieldId("uplift")}
            type="text"
            maxLength={100}
            value={values.uplift}
            disabled={isDisabled("uplift")}
            onChange={(e) => onChange("uplift", e.target.value)}
            placeholder="e.g. CPI capped at 3%"
            className={getFieldInputClass(false)}
          />
          {renderLockedHint("uplift")}
        </div>

        <div className="flex items-end pb-2">
          <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-(--color-foreground)">
            <input
              id={fieldId("auto-renewal")}
              type="checkbox"
              checked={values.auto_renewal}
              disabled={isDisabled("auto_renewal")}
              onChange={(e) => onChange("auto_renewal", e.target.checked)}
              className="h-4 w-4 cursor-pointer rounded border-(--color-border) accent-(--color-accent) disabled:cursor-not-allowed"
            />
            Auto-renewal enabled
          </label>
        </div>

        <div className="sm:col-span-2">
          <label htmlFor={fieldId("source-ref")} className={LABEL_CLASS}>
            Legacy location (SharePoint, reference only)
          </label>
          <input
            id={fieldId("source-ref")}
            type="url"
            inputMode="url"
            maxLength={500}
            value={values.source_reference}
            disabled={isDisabled("source_reference")}
            onChange={(e) => onChange("source_reference", e.target.value)}
            onBlur={() => onBlurField?.("source_reference")}
            placeholder="https://northstar.sharepoint.com/sites/procurement/contracts/..."
            aria-invalid={Boolean(errors.source_reference)}
            aria-describedby={
              errors.source_reference
                ? errorId("source_reference")
                : sourceReferenceHint
                  ? fieldId("source-ref-hint")
                  : undefined
            }
            className={getFieldInputClass(Boolean(errors.source_reference))}
          />
          {errors.source_reference ? (
            <FieldError id={errorId("source_reference")} message={errors.source_reference} />
          ) : (
            sourceReferenceHint && (
              <p
                id={fieldId("source-ref-hint")}
                className="mt-1 text-xs text-(--color-muted-foreground)"
              >
                {sourceReferenceHint}
              </p>
            )
          )}
        </div>

        {showConfidential && (
          <div className="sm:col-span-2">
            <div
              className={
                confidentialVariant === "card"
                  ? "flex items-start gap-2.5 rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-3 py-2.5"
                  : "flex items-start gap-2"
              }
            >
              <input
                id={fieldId("confidential")}
                type="checkbox"
                checked={values.confidential}
                disabled={confidentialLocked}
                onChange={(e) => onChange("confidential", e.target.checked)}
                className="mt-0.5 h-4 w-4 cursor-pointer rounded border-(--color-border) accent-(--color-accent) disabled:cursor-not-allowed"
              />
              <label
                htmlFor={fieldId("confidential")}
                className={
                  confidentialVariant === "card"
                    ? "cursor-pointer text-xs"
                    : `${LABEL_CLASS} cursor-pointer`
                }
              >
                <span className="block font-semibold text-(--color-foreground)">
                  Confidential
                </span>
                <span className="mt-0.5 block font-normal text-(--color-muted-foreground)">
                  {confidentialLocked
                    ? "Only an Admin can remove the confidential flag."
                    : "Only the owner, creator, assigned approvers and Admin can see confidential contracts."}
                </span>
              </label>
            </div>
          </div>
        )}
      </div>

      <div className={nextActionHeading ? "border-t border-(--color-border) pt-4" : undefined}>
        {nextActionHeading && (
          <h2 className="text-xs font-bold uppercase tracking-wider text-(--color-muted-foreground)">
            {nextActionHeading}
          </h2>
        )}
        <div
          className={`${nextActionHeading ? "mt-3 " : ""}grid grid-cols-1 gap-3 sm:grid-cols-3`}
        >
          <div className="sm:col-span-3">
            <label htmlFor={fieldId("next-text")} className={LABEL_CLASS}>
              Next action description
            </label>
            <input
              id={fieldId("next-text")}
              type="text"
              maxLength={300}
              value={values.next_action_text}
              onChange={(e) => onChange("next_action_text", e.target.value)}
              placeholder="Finance pricing confirmation"
              className={getFieldInputClass(false)}
            />
          </div>
          <div>
            <label htmlFor={fieldId("next-owner")} className={LABEL_CLASS}>
              Next action owner
            </label>
            <SearchableSelect
              id={fieldId("next-owner")}
              value={values.next_action_owner_id}
              options={nextOwnerOptions}
              onChange={(v) => onChange("next_action_owner_id", v)}
              placeholder="None"
              listboxLabel="Next action owners"
              emptyMessage="No matching users found."
              error={errors.next_action_owner_id}
              errorId={errorId("next_action_owner_id")}
              allowEmpty
              clearError={
                onClearError ? () => onClearError("next_action_owner_id") : undefined
              }
              onInvalid={
                onInvalidSelect
                  ? (reason, raw) => onInvalidSelect("next_action_owner_id", reason, raw)
                  : undefined
              }
            />
            <FieldError
              id={errorId("next_action_owner_id")}
              message={errors.next_action_owner_id ?? null}
            />
          </div>
          <div>
            <label htmlFor={fieldId("next-due")} className={LABEL_CLASS}>
              Next action due
            </label>
            <input
              id={fieldId("next-due")}
              type="date"
              value={values.next_action_due}
              onChange={(e) => onChange("next_action_due", e.target.value)}
              className="mt-1 h-9.5 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-3 text-sm text-(--color-foreground)"
            />
          </div>
        </div>
      </div>
    </>
  );
}

import { useQueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";
import { useState, useRef, type FormEvent } from "react";
import {
  createSupplier,
  isApiError,
  updateSupplier,
  withRequestConcurrency,
  type Supplier,
  type ErpSupplier,
} from "../../api";
import { isStaleVersionError, useStableIdempotencyKey } from "../../utils/concurrency";
import {
  COUNTRIES,
  filterCountries,
  formatCountryLabel,
  INVALID_COUNTRY_ERROR,
  REQUIRED_COUNTRY_ERROR,
  resolveCountryCode,
} from "../../utils/countries";
import { formatApiError } from "../../utils/format";
import {
  getFieldInputClass,
  validateEmailFormat,
  validateRequiredField,
} from "../../utils/validation";
import { FieldError } from "../common/FieldError";
import { ErpLookupPanel } from "./ErpLookupPanel";
import {
  SearchableSelect,
  type SearchableSelectOption,
} from "../common/SearchableSelect";

const COUNTRY_OPTIONS: SearchableSelectOption[] = COUNTRIES.map((c) => ({
  value: c.code,
  code: c.code,
  displayLabel: c.name,
  label: formatCountryLabel(c),
}));

interface QuickSupplierModalProps {
  supplier?: Supplier;
  onClose: () => void;
  onSaved: (supplier: Supplier) => void;
}

export function QuickSupplierModal({
  supplier,
  onClose,
  onSaved,
}: QuickSupplierModalProps) {
  const isEditing = supplier !== undefined;
  const queryClient = useQueryClient();
  const initialCountry = supplier?.country?.trim().toUpperCase() ?? "LU";

  const [name, setName] = useState(supplier?.name ?? "");
  const [nameError, setNameError] = useState<string | null>(null);
  const [country, setCountry] = useState(initialCountry);
  const [countryError, setCountryError] = useState<string | null>(null);
  const [category, setCategory] = useState(supplier?.category ?? "");
  const [categoryError, setCategoryError] = useState<string | null>(null);
  const [erpReference, setErpReference] = useState(
    supplier?.erp_reference ?? "",
  );
  const [contactName, setContactName] = useState(supplier?.contact_name ?? "");
  const [contactEmail, setContactEmail] = useState(
    supplier?.contact_email ?? "",
  );
  const [contactEmailError, setContactEmailError] = useState<string | null>(
    null,
  );
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [fromErp, setFromErp] = useState(false);

  function handleErpSelect(record: ErpSupplier) {
    setName(record.name);
    setNameError(null);
    setCountry(record.country);
    setCountryError(null);
    setCategory(record.category);
    setCategoryError(null);
    setErpReference(record.erp_reference);
    setContactName(record.contact_name ?? "");
    setContactEmail(record.contact_email ?? "");
    setContactEmailError(null);
    setFromErp(true);
    setErrorMsg(null);
  }
  const [submitting, setSubmitting] = useState(false);
  const submittingRef = useRef(false);
  const { getKeyFor, clearKey } = useStableIdempotencyKey();

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (submittingRef.current) return;
    setErrorMsg(null);

    const trimmedName = name.trim();
    const resolvedCountry = resolveCountryCode(country);
    const trimmedCategory = category.trim();

    const nextNameErr = validateRequiredField(name, "Supplier name", {
      minLength: 2,
    });
    const nextCountryErr = resolvedCountry
      ? null
      : (countryError ?? REQUIRED_COUNTRY_ERROR);
    const nextCategoryErr = validateRequiredField(category, "Category");
    const nextEmailErr = validateEmailFormat(contactEmail, {
      required: false,
    });

    setNameError(nextNameErr);
    setCountryError(nextCountryErr);
    setCategoryError(nextCategoryErr);
    setContactEmailError(nextEmailErr);

    if (nextNameErr || nextCountryErr || nextCategoryErr || nextEmailErr) {
      return;
    }
    if (!resolvedCountry) {
      return;
    }
    setCountry(resolvedCountry);

    const fallbackMsg = isEditing
      ? "Unable to update supplier. Please try again."
      : "Unable to register supplier. Please try again.";

    submittingRef.current = true;
    setSubmitting(true);
    try {
      const saved = isEditing
        ? await (() => {
            const payload = {
              name: trimmedName,
              country: resolvedCountry,
              category: trimmedCategory,
              erp_reference: erpReference.trim() || null,
              contact_name: contactName.trim() || null,
              contact_email: contactEmail.trim() || null,
            };
            const idempotencyKey = getKeyFor({
              id: supplier.id,
              version: supplier.version,
              payload,
            });
            return withRequestConcurrency(
              { idempotencyKey, ifMatch: supplier.version },
              () => updateSupplier(supplier.id, payload),
            );
          })()
        : await (() => {
            const payload = {
              name: trimmedName,
              country: resolvedCountry,
              category: trimmedCategory,
              erp_reference: erpReference.trim() || undefined,
              contact_name: contactName.trim() || undefined,
              contact_email: contactEmail.trim() || undefined,
            };
            const idempotencyKey = getKeyFor(payload);
            return withRequestConcurrency({ idempotencyKey }, () =>
              createSupplier(payload),
            );
          })();

      clearKey();
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["suppliers"] }),
        queryClient.invalidateQueries({ queryKey: ["contracts"] }),
        queryClient.invalidateQueries({ queryKey: ["contract-detail"] }),
      ]);
      onSaved(saved);
    } catch (err: unknown) {
      if (isStaleVersionError(err)) {
        void queryClient.invalidateQueries({ queryKey: ["suppliers"] });
      }
      if (isApiError(err)) {
        const nameDetail = err.details.find((d) => d.field === "name");
        const countryDetail = err.details.find((d) => d.field === "country");
        const categoryDetail = err.details.find((d) => d.field === "category");
        const emailDetail = err.details.find(
          (d) => d.field === "contact_email",
        );
        if (nameDetail) {
          setNameError(nameDetail.issue);
        }
        if (countryDetail) {
          setCountryError(countryDetail.issue);
        }
        if (categoryDetail) {
          setCategoryError(categoryDetail.issue);
        }
        if (emailDetail) {
          setContactEmailError(emailDetail.issue);
        }
        const handledFields = new Set([
          "name",
          "country",
          "category",
          "contact_email",
        ]);
        const remainingDetails = err.details.filter(
          (d) => !handledFields.has(d.field),
        );
        if (
          remainingDetails.length > 0 ||
          (!nameDetail && !countryDetail && !categoryDetail && !emailDetail)
        ) {
          setErrorMsg(formatApiError(err, fallbackMsg));
        }
      } else {
        setErrorMsg(formatApiError(err, fallbackMsg));
      }
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={
        isEditing
          ? `Edit supplier ${supplier.supplier_code}`
          : "Register new supplier"
      }
      className="fixed inset-0 z-50 flex items-center justify-center bg-(--color-overlay) p-4 backdrop-blur-xs"
    >
      <div className="w-full max-w-lg rounded-md border border-(--color-border) bg-(--color-card) shadow-xl">
        <div className="flex items-center justify-between border-b border-(--color-border) px-5 py-3.5">
          <h3 className="text-base font-bold text-(--color-foreground)">
            {isEditing
              ? `Edit Supplier · ${supplier.supplier_code}`
              : "Register New Supplier"}
          </h3>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close supplier modal"
            className="cursor-pointer rounded-sm p-1 text-(--color-muted-foreground) hover:bg-(--color-surface-subtle) hover:text-(--color-foreground) focus-visible:outline-2 focus-visible:outline-(--color-ring)"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <form onSubmit={handleSubmit} noValidate className="space-y-4 p-5">
          {!isEditing && <ErpLookupPanel onSelect={handleErpSelect} />}
          {!isEditing && (
            <p className="text-xs text-(--color-muted-foreground)">
              {fromErp
                ? "From ERP (simulated): name and country must stay as in the ERP supplier master."
                : "Not from ERP: a supplier saved without an ERP reference is shown as Unverified."}
            </p>
          )}
          {errorMsg && (
            <div
              role="alert"
              className="rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-3.5 py-2 text-xs font-medium text-(--color-danger-fg)"
            >
              {errorMsg}
            </div>
          )}

          <div>
            <label
              htmlFor="sup-name"
              className="block text-xs font-semibold text-(--color-foreground)"
            >
              Supplier name *
            </label>
            <input
              id="sup-name"
              type="text"
              required
              minLength={2}
              maxLength={150}
              value={name}
              aria-invalid={Boolean(nameError)}
              aria-describedby={nameError ? "sup-name-error" : undefined}
              onChange={(e) => {
                const next = e.target.value;
                setName(next);
                if (nameError) {
                  setNameError(
                    validateRequiredField(next, "Supplier name", {
                      minLength: 2,
                    }),
                  );
                }
              }}
              onBlur={() =>
                setNameError(
                  validateRequiredField(name, "Supplier name", {
                    minLength: 2,
                  }),
                )
              }
              placeholder="Apex IT Services"
              className={getFieldInputClass(Boolean(nameError))}
            />
            <FieldError id="sup-name-error" message={nameError} />
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor="sup-country"
                className="block text-xs font-semibold text-(--color-foreground)"
              >
                Country (ISO alpha-2) *
              </label>
              <SearchableSelect
                id="sup-country"
                value={country}
                options={COUNTRY_OPTIONS}
                onChange={setCountry}
                placeholder="Type country or code (e.g. LU)"
                listboxLabel="Countries"
                emptyMessage="No matching countries found."
                error={countryError}
                errorId="sup-country-error"
                required
                clearError={() => setCountryError(null)}
                onInvalid={(reason) =>
                  setCountryError(
                    reason === "empty"
                      ? REQUIRED_COUNTRY_ERROR
                      : INVALID_COUNTRY_ERROR,
                  )
                }
                resolveInput={(raw) => resolveCountryCode(raw)}
                filterOptions={(query) =>
                  filterCountries(query).map((c) => ({
                    value: c.code,
                    code: c.code,
                    displayLabel: c.name,
                    label: formatCountryLabel(c),
                  }))
                }
              />

              {countryError && (
                <p
                  id="sup-country-error"
                  role="alert"
                  className="mt-1 text-xs font-medium text-(--color-destructive)"
                >
                  {countryError}
                </p>
              )}
            </div>

            <div>
              <label
                htmlFor="sup-category"
                className="block text-xs font-semibold text-(--color-foreground)"
              >
                Category *
              </label>
              <input
                id="sup-category"
                type="text"
                required
                maxLength={80}
                value={category}
                aria-invalid={Boolean(categoryError)}
                aria-describedby={
                  categoryError ? "sup-category-error" : undefined
                }
                onChange={(e) => {
                  const next = e.target.value;
                  setCategory(next);
                  if (categoryError) {
                    setCategoryError(validateRequiredField(next, "Category"));
                  }
                }}
                onBlur={() =>
                  setCategoryError(validateRequiredField(category, "Category"))
                }
                placeholder="IT Services"
                className={getFieldInputClass(Boolean(categoryError))}
              />
              <FieldError id="sup-category-error" message={categoryError} />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor="sup-erp"
                className="block text-xs font-semibold text-(--color-foreground)"
              >
                ERP reference
              </label>
              <input
                id="sup-erp"
                type="text"
                maxLength={40}
                value={erpReference}
                onChange={(e) => {
                  setErpReference(e.target.value);
                  setFromErp(false);
                }}
                placeholder="ERP-VEND-10427"
                className={getFieldInputClass(false)}
              />
            </div>

            <div>
              <label
                htmlFor="sup-contact-name"
                className="block text-xs font-semibold text-(--color-foreground)"
              >
                Contact name
              </label>
              <input
                id="sup-contact-name"
                type="text"
                maxLength={120}
                value={contactName}
                onChange={(e) => setContactName(e.target.value)}
                placeholder="Marc Schmit"
                className={getFieldInputClass(false)}
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="sup-contact-email"
              className="block text-xs font-semibold text-(--color-foreground)"
            >
              Contact email
            </label>
            <input
              id="sup-contact-email"
              type="email"
              value={contactEmail}
              aria-invalid={Boolean(contactEmailError)}
              aria-describedby={
                contactEmailError ? "sup-contact-email-error" : undefined
              }
              onChange={(e) => {
                const next = e.target.value;
                setContactEmail(next);
                if (contactEmailError) {
                  setContactEmailError(
                    validateEmailFormat(next, { required: false }),
                  );
                }
              }}
              onBlur={() =>
                setContactEmailError(
                  validateEmailFormat(contactEmail, { required: false }),
                )
              }
              placeholder="contracts@supplier.test"
              className={getFieldInputClass(Boolean(contactEmailError))}
            />
            {contactEmailError && (
              <p
                id="sup-contact-email-error"
                role="alert"
                className="mt-1 text-xs font-medium text-(--color-destructive)"
              >
                {contactEmailError}
              </p>
            )}
          </div>

          <div className="flex justify-end gap-2.5 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="h-9 cursor-pointer rounded-sm border border-(--color-border) bg-(--color-card) px-4 text-xs font-semibold text-(--color-muted-foreground) hover:bg-(--color-surface-subtle) hover:text-(--color-foreground)"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="h-9 cursor-pointer rounded-sm bg-(--color-primary) px-4 text-xs font-semibold text-(--color-on-primary) transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {submitting
                ? "Saving..."
                : isEditing
                  ? "Save changes"
                  : "Register supplier"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

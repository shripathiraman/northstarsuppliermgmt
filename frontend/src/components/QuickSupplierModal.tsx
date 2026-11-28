import { useQueryClient } from "@tanstack/react-query";
import { Check, ChevronDown, X } from "lucide-react";
import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type FocusEvent,
  type FormEvent,
  type KeyboardEvent,
} from "react";
import {
  createSupplier,
  isApiError,
  updateSupplier,
  type Supplier,
} from "../api";
import {
  COUNTRIES,
  filterCountries,
  formatCountryLabel,
  resolveCountryCode,
  validateCountryInput,
  type CountryOption,
} from "../utils/countries";
import { formatApiError } from "../utils/format";
import { validateEmailFormat } from "../utils/validation";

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
  const [country, setCountry] = useState(initialCountry);
  const [countryQuery, setCountryQuery] = useState(() =>
    formatCountryLabel(initialCountry),
  );
  const [isCountryOpen, setIsCountryOpen] = useState(false);
  const [isFilteringCountries, setIsFilteringCountries] = useState(false);
  const [activeCountryIndex, setActiveCountryIndex] = useState(0);
  const [countryError, setCountryError] = useState<string | null>(null);
  const [category, setCategory] = useState(supplier?.category ?? "");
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
  const [submitting, setSubmitting] = useState(false);

  const countryContainerRef = useRef<HTMLDivElement>(null);
  const countryInputRef = useRef<HTMLInputElement>(null);
  const selectAllOnMouseUpRef = useRef(false);

  const filteredCountries = useMemo(
    () =>
      isFilteringCountries ? filterCountries(countryQuery) : [...COUNTRIES],
    [isFilteringCountries, countryQuery],
  );

  useEffect(() => {
    if (!isCountryOpen) return;
    function handleOutsideClick(event: MouseEvent) {
      if (
        countryContainerRef.current &&
        !countryContainerRef.current.contains(event.target as Node)
      ) {
        setIsCountryOpen(false);
        setIsFilteringCountries(false);
      }
    }
    document.addEventListener("mousedown", handleOutsideClick);
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, [isCountryOpen]);

  function selectCountryOption(opt: CountryOption) {
    setCountry(opt.code);
    setCountryQuery(formatCountryLabel(opt));
    setIsCountryOpen(false);
    setIsFilteringCountries(false);
    setCountryError(null);
  }

  function handleCountryBlur(e: FocusEvent<HTMLDivElement>) {
    const nextFocused = e.relatedTarget as Node | null;
    if (nextFocused && countryContainerRef.current?.contains(nextFocused)) {
      return;
    }
    setIsCountryOpen(false);
    setIsFilteringCountries(false);

    const resolved = resolveCountryCode(countryQuery);
    if (resolved) {
      setCountry(resolved);
      setCountryQuery(formatCountryLabel(resolved));
      setCountryError(null);
    } else {
      setCountry("");
      setCountryError(validateCountryInput(countryQuery));
    }
  }

  function handleCountryKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (!isCountryOpen) {
        setIsCountryOpen(true);
        setActiveCountryIndex(0);
      } else if (filteredCountries.length > 0) {
        setActiveCountryIndex((prev) => (prev + 1) % filteredCountries.length);
      }
      return;
    }
    if (e.key === "ArrowUp") {
      e.preventDefault();
      if (!isCountryOpen) {
        setIsCountryOpen(true);
        setActiveCountryIndex(Math.max(filteredCountries.length - 1, 0));
      } else if (filteredCountries.length > 0) {
        setActiveCountryIndex(
          (prev) =>
            (prev - 1 + filteredCountries.length) % filteredCountries.length,
        );
      }
      return;
    }
    if (e.key === "Enter" && isCountryOpen) {
      if (filteredCountries.length > 0) {
        e.preventDefault();
        const chosen =
          filteredCountries[activeCountryIndex] ?? filteredCountries[0];
        selectCountryOption(chosen);
      }
      return;
    }
    if (e.key === "Escape" && isCountryOpen) {
      e.preventDefault();
      e.stopPropagation();
      setIsCountryOpen(false);
      setIsFilteringCountries(false);
    }
  }

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setErrorMsg(null);

    const trimmedName = name.trim();
    const resolvedCountry = resolveCountryCode(countryQuery);
    const trimmedCategory = category.trim();

    if (trimmedName.length < 2) {
      setErrorMsg("Supplier name must be at least 2 characters.");
      return;
    }
    if (!resolvedCountry) {
      setCountryError(validateCountryInput(countryQuery));
      return;
    }
    setCountry(resolvedCountry);
    setCountryQuery(formatCountryLabel(resolvedCountry));
    setCountryError(null);

    if (!trimmedCategory) {
      setErrorMsg("Category is required.");
      return;
    }

    const nextEmailErr = validateEmailFormat(contactEmail, {
      required: false,
    });
    if (nextEmailErr) {
      setContactEmailError(nextEmailErr);
      return;
    }
    setContactEmailError(null);

    const fallbackMsg = isEditing
      ? "Unable to update supplier. Please try again."
      : "Unable to register supplier. Please try again.";

    setSubmitting(true);
    try {
      const saved = isEditing
        ? await updateSupplier(supplier.id, {
            name: trimmedName,
            country: resolvedCountry,
            category: trimmedCategory,
            erp_reference: erpReference.trim() || null,
            contact_name: contactName.trim() || null,
            contact_email: contactEmail.trim() || null,
          })
        : await createSupplier({
            name: trimmedName,
            country: resolvedCountry,
            category: trimmedCategory,
            erp_reference: erpReference.trim() || undefined,
            contact_name: contactName.trim() || undefined,
            contact_email: contactEmail.trim() || undefined,
          });

      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["suppliers"] }),
        queryClient.invalidateQueries({ queryKey: ["contracts"] }),
        queryClient.invalidateQueries({ queryKey: ["contract-detail"] }),
      ]);
      onSaved(saved);
    } catch (err: unknown) {
      if (isApiError(err)) {
        const countryDetail = err.details.find((d) => d.field === "country");
        const emailDetail = err.details.find(
          (d) => d.field === "contact_email",
        );
        if (countryDetail) {
          setCountryError(countryDetail.issue);
        }
        if (emailDetail) {
          setContactEmailError(emailDetail.issue);
        }
        const remainingDetails = err.details.filter(
          (d) => d.field !== "country" && d.field !== "contact_email",
        );
        if (
          remainingDetails.length > 0 ||
          (!countryDetail && !emailDetail)
        ) {
          setErrorMsg(formatApiError(err, fallbackMsg));
        }
      } else {
        setErrorMsg(formatApiError(err, fallbackMsg));
      }
    } finally {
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
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#14213d]/60 p-4 backdrop-blur-xs"
    >
      <div className="w-full max-w-lg rounded-xl border border-[#e4e7ec] bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-[#e4e7ec] px-5 py-3.5">
          <h3 className="text-base font-bold text-[#1c2333]">
            {isEditing
              ? `Edit Supplier · ${supplier.supplier_code}`
              : "Register New Supplier"}
          </h3>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close supplier modal"
            className="rounded-lg p-1 text-[#667085] hover:bg-slate-100 hover:text-[#1c2333] focus-visible:outline-2 focus-visible:outline-[#1d4ed8]"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <form onSubmit={handleSubmit} noValidate className="space-y-4 p-5">
          {errorMsg && (
            <div
              role="alert"
              className="rounded-lg bg-[#fdecea] px-3.5 py-2 text-xs font-medium text-[#b42318]"
            >
              {errorMsg}
            </div>
          )}

          <div>
            <label
              htmlFor="sup-name"
              className="block text-xs font-semibold text-[#1c2333]"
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
              onChange={(e) => setName(e.target.value)}
              placeholder="Apex IT Services"
              className="mt-1 h-9.5 w-full rounded-lg border border-[#d0d5dd] px-3 text-sm focus:border-[#1d4ed8] focus:outline-2 focus:outline-[#1d4ed8]/25"
            />
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div
              ref={countryContainerRef}
              onBlur={handleCountryBlur}
              className="relative"
            >
              <label
                htmlFor="sup-country"
                className="block text-xs font-semibold text-[#1c2333]"
              >
                Country (ISO alpha-2) *
              </label>
              <div className="relative mt-1">
                <input
                  ref={countryInputRef}
                  id="sup-country"
                  type="text"
                  role="combobox"
                  aria-autocomplete="list"
                  aria-expanded={isCountryOpen}
                  aria-controls="sup-country-listbox"
                  aria-activedescendant={
                    isCountryOpen && filteredCountries[activeCountryIndex]
                      ? `sup-country-option-${filteredCountries[activeCountryIndex].code}`
                      : undefined
                  }
                  aria-invalid={Boolean(countryError)}
                  aria-describedby={
                    countryError ? "sup-country-error" : undefined
                  }
                  required
                  value={countryQuery}
                  onFocus={(e) => {
                    setIsCountryOpen(true);
                    setIsFilteringCountries(false);
                    setActiveCountryIndex(0);
                    e.currentTarget.select();
                    selectAllOnMouseUpRef.current = true;
                  }}
                  onMouseUp={(e) => {
                    if (selectAllOnMouseUpRef.current) {
                      e.preventDefault();
                      selectAllOnMouseUpRef.current = false;
                    }
                  }}
                  onChange={(e) => {
                    const nextQuery = e.target.value;
                    setCountryQuery(nextQuery);
                    setIsCountryOpen(true);
                    setIsFilteringCountries(true);
                    setActiveCountryIndex(0);
                    const exact = resolveCountryCode(nextQuery);
                    setCountry(exact ?? "");
                    if (countryError) {
                      setCountryError(null);
                    }
                  }}
                  onKeyDown={handleCountryKeyDown}
                  placeholder="Type country or code (e.g. LU)"
                  autoComplete="off"
                  className={`h-9.5 w-full rounded-lg border pr-8 pl-3 text-sm focus:outline-2 ${
                    countryError
                      ? "border-[#b42318] focus:border-[#b42318] focus:outline-[#b42318]/25"
                      : "border-[#d0d5dd] focus:border-[#1d4ed8] focus:outline-[#1d4ed8]/25"
                  }`}
                />
                <button
                  type="button"
                  tabIndex={-1}
                  aria-label="Toggle country list"
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => {
                    if (isCountryOpen) {
                      setIsCountryOpen(false);
                      setIsFilteringCountries(false);
                    } else {
                      setIsCountryOpen(true);
                      setIsFilteringCountries(false);
                      setActiveCountryIndex(0);
                      countryInputRef.current?.focus();
                    }
                  }}
                  className="absolute inset-y-0 right-0 flex items-center px-2.5 text-[#667085] hover:text-[#1c2333]"
                >
                  <ChevronDown
                    className={`h-4 w-4 transition-transform ${
                      isCountryOpen ? "rotate-180" : ""
                    }`}
                    aria-hidden="true"
                  />
                </button>
              </div>

              {isCountryOpen && (
                <ul
                  id="sup-country-listbox"
                  role="listbox"
                  aria-label="Countries"
                  className="absolute z-20 mt-1 max-h-56 w-full overflow-y-auto rounded-lg border border-[#d0d5dd] bg-white py-1 shadow-lg"
                >
                  {filteredCountries.length === 0 ? (
                    <li className="px-3 py-2 text-xs text-[#667085]">
                      No matching countries found.
                    </li>
                  ) : (
                    filteredCountries.map((opt, idx) => {
                      const isSelected = opt.code === country;
                      const isActive = idx === activeCountryIndex;
                      return (
                        <li key={opt.code} role="presentation">
                          <button
                            type="button"
                            id={`sup-country-option-${opt.code}`}
                            role="option"
                            tabIndex={-1}
                            aria-selected={isSelected}
                            onMouseDown={(e) => e.preventDefault()}
                            onClick={() => selectCountryOption(opt)}
                            onMouseEnter={() => setActiveCountryIndex(idx)}
                            className={`flex w-full cursor-pointer items-center justify-between gap-2 px-3 py-1.5 text-left text-xs ${
                              isActive
                                ? "bg-[#eff4ff] text-[#14213d]"
                                : "text-[#1c2333] hover:bg-slate-50"
                            }`}
                          >
                            <span className="truncate">
                              <span className="mr-2 inline-block w-6 font-mono font-semibold text-[#14213d]">
                                {opt.code}
                              </span>
                              {opt.name}
                            </span>
                            {isSelected && (
                              <Check
                                className="h-3.5 w-3.5 shrink-0 text-[#1d4ed8]"
                                aria-hidden="true"
                              />
                            )}
                          </button>
                        </li>
                      );
                    })
                  )}
                </ul>
              )}

              {countryError && (
                <p
                  id="sup-country-error"
                  role="alert"
                  className="mt-1 text-xs font-medium text-[#b42318]"
                >
                  {countryError}
                </p>
              )}
            </div>

            <div>
              <label
                htmlFor="sup-category"
                className="block text-xs font-semibold text-[#1c2333]"
              >
                Category *
              </label>
              <input
                id="sup-category"
                type="text"
                required
                maxLength={80}
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                placeholder="IT Services"
                className="mt-1 h-9.5 w-full rounded-lg border border-[#d0d5dd] px-3 text-sm focus:border-[#1d4ed8] focus:outline-2 focus:outline-[#1d4ed8]/25"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor="sup-erp"
                className="block text-xs font-semibold text-[#1c2333]"
              >
                ERP reference
              </label>
              <input
                id="sup-erp"
                type="text"
                maxLength={40}
                value={erpReference}
                onChange={(e) => setErpReference(e.target.value)}
                placeholder="ERP-VEND-10427"
                className="mt-1 h-9.5 w-full rounded-lg border border-[#d0d5dd] px-3 text-sm focus:border-[#1d4ed8] focus:outline-2 focus:outline-[#1d4ed8]/25"
              />
            </div>

            <div>
              <label
                htmlFor="sup-contact-name"
                className="block text-xs font-semibold text-[#1c2333]"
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
                className="mt-1 h-9.5 w-full rounded-lg border border-[#d0d5dd] px-3 text-sm focus:border-[#1d4ed8] focus:outline-2 focus:outline-[#1d4ed8]/25"
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="sup-contact-email"
              className="block text-xs font-semibold text-[#1c2333]"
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
              className={`mt-1 h-9.5 w-full rounded-lg border px-3 text-sm focus:outline-2 ${
                contactEmailError
                  ? "border-[#b42318] focus:border-[#b42318] focus:outline-[#b42318]/25"
                  : "border-[#d0d5dd] focus:border-[#1d4ed8] focus:outline-[#1d4ed8]/25"
              }`}
            />
            {contactEmailError && (
              <p
                id="sup-contact-email-error"
                role="alert"
                className="mt-1 text-xs font-medium text-[#b42318]"
              >
                {contactEmailError}
              </p>
            )}
          </div>

          <div className="flex justify-end gap-2.5 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="h-9 rounded-lg border border-[#e4e7ec] bg-white px-4 text-xs font-semibold text-[#475467] hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="h-9 rounded-lg bg-[#14213d] px-4 text-xs font-semibold text-white hover:bg-[#1f2f52] disabled:opacity-60"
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

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import {
  createContract,
  fetchDuplicateCandidates,
  updateContract,
  fetchSuppliers,
  fetchUsers,
  getLastResponseVersion,
  replaceContractApprovers,
  uploadContractVersion,
  withRequestConcurrency,
  type ApprovalInput,
  type ContractCategory,
  type ContractDetail,
  type ContractStatus,
  type ContractType,
  type Supplier,
} from "../../../api";
import { isStaleVersionError, useStableIdempotencyKey } from "../../../utils/concurrency";
import { getCountryName } from "../../../utils/countries";
import {
  categoryFromSupplier,
  formatApiError,
  formatDate,
  formatUserRole,
} from "../../../utils/format";
import {
  getFieldInputClass,
  validateRequiredField,
} from "../../../utils/validation";
import { FieldError } from "../../common/FieldError";
import { QuickSupplierModal } from "../../suppliers/QuickSupplierModal";
import {
  SearchableSelect,
  type SearchableSelectOption,
} from "../../common/SearchableSelect";
import { Step2VersionUpload } from "./Step2VersionUpload";
import { Step3ApproversReview } from "./Step3ApproversReview";
import {
  CONTRACT_CATEGORY_OPTIONS,
  CONTRACT_STATUS_OPTIONS,
  CONTRACT_TYPE_OPTIONS,
  MAX_UPLOAD_BYTES,
  calculateNoticeDeadline,
  type ApproverRowDraft,
  type CreateContractWizardProps,
  type Step,
  validateSourceReference,
} from "./types";
import { WizardHeader } from "./WizardHeader";

export function CreateContractWizard({
  onCancel,
  onComplete,
  canSetConfidential = true,
  resumeContract = null,
}: CreateContractWizardProps) {
  const queryClient = useQueryClient();
  const isResume = resumeContract !== null;
  const [step, setStep] = useState<Step>(() =>
    resumeContract ? (resumeContract.current_version ? 3 : 2) : 1,
  );
  const [createdContract, setCreatedContract] = useState<ContractDetail | null>(
    resumeContract,
  );
  const [showSupplierModal, setShowSupplierModal] = useState(false);

  // Step 1 state
  const [title, setTitle] = useState("");
  const [debouncedTitle, setDebouncedTitle] = useState("");
  const [duplicateAcknowledged, setDuplicateAcknowledged] = useState(false);
  const [titleError, setTitleError] = useState<string | null>(null);
  const [supplierId, setSupplierId] = useState("");
  const [recentSupplier, setRecentSupplier] = useState<Supplier | null>(null);
  const [supplierError, setSupplierError] = useState<string | null>(null);
  const [ownerUserId, setOwnerUserId] = useState("");
  const [ownerError, setOwnerError] = useState<string | null>(null);
  const [contractType, setContractType] = useState<ContractType | "">("SERVICES");
  const [contractTypeError, setContractTypeError] = useState<string | null>(null);
  const [category, setCategory] = useState<ContractCategory | "">("");
  const [categoryError, setCategoryError] = useState<string | null>(null);
  // Once the user picks a category themselves, a supplier change no longer overrides it.
  const [categoryTouched, setCategoryTouched] = useState(false);
  const [sourceReference, setSourceReference] = useState("");
  const [sourceReferenceError, setSourceReferenceError] = useState<string | null>(null);
  const [confidential, setConfidential] = useState(false);
  const [status, setStatus] = useState<ContractStatus | "">("DRAFT");
  const [statusError, setStatusError] = useState<string | null>(null);
  const [startDate, setStartDate] = useState("");
  const [startDateError, setStartDateError] = useState<string | null>(null);
  const [expiryDate, setExpiryDate] = useState("");
  const [expiryDateError, setExpiryDateError] = useState<string | null>(null);
  const [noticePeriodDays, setNoticePeriodDays] = useState("60");
  const [noticePeriodError, setNoticePeriodError] = useState<string | null>(
    null,
  );
  const [valueAmount, setValueAmount] = useState("");
  const [currency, setCurrency] = useState("EUR");
  const [nextActionText, setNextActionText] = useState("");
  const [nextActionOwnerId, setNextActionOwnerId] = useState("");
  const [nextActionOwnerError, setNextActionOwnerError] = useState<string | null>(
    null,
  );
  const [nextActionDue, setNextActionDue] = useState("");
  const [step1Error, setStep1Error] = useState<string | null>(null);
  const [step1Submitting, setStep1Submitting] = useState(false);

  // Step 2 state
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isDraggingFile, setIsDraggingFile] = useState(false);
  const [versionStatus, setVersionStatus] = useState<"DRAFT" | "">(
    "DRAFT",
  );
  const [versionStatusError, setVersionStatusError] = useState<string | null>(
    null,
  );
  const [versionNote, setVersionNote] = useState("");
  const [step2Error, setStep2Error] = useState<string | null>(null);
  const [step2Submitting, setStep2Submitting] = useState(false);

  // Step 3 state
  const [approvers, setApprovers] = useState<ApproverRowDraft[]>(() =>
    resumeContract && resumeContract.approvals.length > 0
      ? [...resumeContract.approvals]
          .sort((a, b) => a.sequence - b.sequence)
          .map((a) => ({
            key: a.id,
            approver_role: a.approver_role,
            approver_user_id: a.approver_user_id,
            status: a.status === "IN_REVIEW" ? "IN_REVIEW" : "PENDING",
            due_date: a.due_date ?? "",
          }))
      : [
          {
            key: "row-1",
            approver_role: "PROCUREMENT",
            approver_user_id: "",
            status: "PENDING",
            due_date: "",
          },
        ],
  );
  const [step3Error, setStep3Error] = useState<string | null>(null);
  const [step3Submitting, setStep3Submitting] = useState(false);

  const submittingLockRef = useRef(false);
  const step1Idempotency = useStableIdempotencyKey();
  const step2Idempotency = useStableIdempotencyKey();
  const step3Idempotency = useStableIdempotencyKey();

  const suppliersQuery = useQuery({
    queryKey: ["suppliers", "ACTIVE"],
    queryFn: () => fetchSuppliers({ status: "ACTIVE", size: 100 }),
  });

  const usersQuery = useQuery({
    queryKey: ["users"],
    queryFn: () => fetchUsers(),
  });

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedTitle(title.trim()), 400);
    return () => clearTimeout(timer);
  }, [title]);

  // Warn-only duplicate check (Q14, Q34) – only while creating, never when re-saving.
  const duplicatesQuery = useQuery({
    queryKey: ["duplicate-check", supplierId, contractType, debouncedTitle],
    queryFn: () =>
      fetchDuplicateCandidates({
        supplierId,
        contractType: contractType || undefined,
        title: debouncedTitle,
      }),
    enabled: Boolean(supplierId) && Boolean(contractType) && createdContract === null,
  });
  const duplicateCandidates = createdContract ? [] : (duplicatesQuery.data ?? []);
  const duplicateSignature = duplicateCandidates.map((d) => d.id).join(",");

  useEffect(() => {
    setDuplicateAcknowledged(false);
  }, [duplicateSignature]);

  const activeSuppliers = useMemo(() => {
    const items = suppliersQuery.data?.items ?? [];
    if (
      recentSupplier &&
      recentSupplier.status === "ACTIVE" &&
      !items.some((s) => s.id === recentSupplier.id)
    ) {
      return [recentSupplier, ...items];
    }
    return items;
  }, [suppliersQuery.data, recentSupplier]);

  const allUsers = useMemo(() => usersQuery.data ?? [], [usersQuery.data]);

  const supplierOptions = useMemo<SearchableSelectOption[]>(
    () =>
      activeSuppliers.map((s) => {
        const countryName = getCountryName(s.country);
        return {
          value: s.id,
          label: `${s.name} (${s.supplier_code} · ${countryName})`,
          searchText: `${s.name} ${s.supplier_code} ${s.country} ${countryName} ${s.category}`,
        };
      }),
    [activeSuppliers],
  );

  const ownerOptions = useMemo<SearchableSelectOption[]>(
    () =>
      allUsers.map((u) => ({
        value: u.id,
        label: `${u.full_name} (${formatUserRole(u.role)})`,
        searchText: `${u.full_name} ${u.role} ${formatUserRole(u.role)} ${u.department ?? ""}`,
      })),
    [allUsers],
  );

  const nextActionOwnerOptions = useMemo<SearchableSelectOption[]>(
    () => [{ value: "", label: "None" }, ...ownerOptions],
    [ownerOptions],
  );

  const noticeCalc = useMemo(
    () =>
      calculateNoticeDeadline(
        startDate,
        expiryDate,
        Number(noticePeriodDays || 0),
      ),
    [startDate, expiryDate, noticePeriodDays],
  );

  function applySupplierCategory(supplier: Supplier | undefined) {
    if (categoryTouched || !supplier) return;
    const derived = categoryFromSupplier(supplier.category);
    if (derived) {
      setCategory(derived);
      setCategoryError(null);
    }
  }

  function handleSupplierChange(id: string) {
    setSupplierId(id);
    applySupplierCategory(activeSuppliers.find((s) => s.id === id));
  }

  function handleSupplierCreated(supplier: Supplier) {
    setRecentSupplier(supplier);
    setSupplierId(supplier.id);
    applySupplierCategory(supplier);
    setSupplierError(null);
    setShowSupplierModal(false);
  }

  function validateNoticePeriod(raw: string): string | null {
    const reqErr = validateRequiredField(raw, "Notice period (days)");
    if (reqErr) return reqErr;
    const days = Number(raw);
    if (!Number.isFinite(days) || days < 0 || days > 730) {
      return "Notice period must be between 0 and 730 days.";
    }
    return null;
  }

  async function handleStep1Submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (submittingLockRef.current) return;
    const nextTitleErr = validateRequiredField(title, "Contract title", {
      minLength: 3,
    });
    const nextSupplierErr = supplierId
      ? null
      : (supplierError ?? "Please select an active supplier.");
    const nextOwnerErr = ownerUserId
      ? null
      : (ownerError ?? "Please select a contract owner.");
    const nextTypeErr = contractType
      ? null
      : (contractTypeError ?? "Please select a contract type.");
    const nextStatusErr = status
      ? null
      : (statusError ?? "Please select an initial status.");
    const nextCategoryErr = category
      ? null
      : (categoryError ?? "Please select a contract category.");
    const nextSourceErr = validateSourceReference(sourceReference);
    const nextStartErr = validateRequiredField(startDate, "Start date");
    const nextExpiryErr = validateRequiredField(expiryDate, "Expiry date");
    const nextNoticeErr = validateNoticePeriod(noticePeriodDays);

    setTitleError(nextTitleErr);
    setSupplierError(nextSupplierErr);
    setOwnerError(nextOwnerErr);
    setContractTypeError(nextTypeErr);
    setStatusError(nextStatusErr);
    setCategoryError(nextCategoryErr);
    setSourceReferenceError(nextSourceErr);
    setStartDateError(nextStartErr);
    setExpiryDateError(nextExpiryErr);
    setNoticePeriodError(nextNoticeErr);

    if (
      nextTitleErr ||
      nextSupplierErr ||
      nextOwnerErr ||
      nextTypeErr ||
      nextStatusErr ||
      nextCategoryErr ||
      nextSourceErr ||
      nextActionOwnerError ||
      nextStartErr ||
      nextExpiryErr ||
      nextNoticeErr
    ) {
      return;
    }
    if (!supplierId || !ownerUserId || !contractType || !status || !category) {
      return;
    }
    if (!createdContract && duplicateCandidates.length > 0 && !duplicateAcknowledged) {
      setStep1Error(
        "This supplier already has a similar open contract. Confirm it is not a duplicate, or cancel.",
      );
      return;
    }
    if (createdContract && supplierId !== createdContract.supplier.id) {
      setSupplierError(
        "The supplier cannot change after the contract is created. Cancel and create a new contract instead.",
      );
      return;
    }
    if (noticeCalc.error) {
      setStep1Error(noticeCalc.error);
      return;
    }
    setStep1Error(null);
    submittingLockRef.current = true;
    setStep1Submitting(true);
    try {
      const parsedValue =
        valueAmount.trim() !== "" ? Number(valueAmount) : undefined;
      const payload = {
        title: title.trim(),
        supplier_id: supplierId,
        owner_user_id: ownerUserId,
        contract_type: contractType,
        status,
        start_date: startDate,
        expiry_date: expiryDate,
        notice_period_days: Number(noticePeriodDays),
        value: parsedValue,
        currency:
          parsedValue !== undefined && currency.trim()
            ? currency.trim().toUpperCase()
            : undefined,
        next_action_text: nextActionText.trim() || undefined,
        next_action_owner_id: nextActionOwnerId || undefined,
        next_action_due: nextActionDue || undefined,
        category,
        source_reference: sourceReference.trim() || undefined,
        ...(canSetConfidential && confidential ? { confidential: true } : {}),
        ...(duplicateCandidates.length > 0 && duplicateAcknowledged
          ? { duplicate_acknowledged: true }
          : {}),
      };
      const idempotencyKey = step1Idempotency.getKeyFor(payload);
      // Going Back to step 1 after the contract exists must update it, never create a second one.
      const contract = createdContract
        ? await withRequestConcurrency(
            { idempotencyKey, ifMatch: createdContract.version ?? null },
            () =>
              updateContract(createdContract.id, {
                title: payload.title,
                owner_user_id: payload.owner_user_id,
                contract_type: payload.contract_type,
                start_date: payload.start_date,
                expiry_date: payload.expiry_date,
                notice_period_days: payload.notice_period_days,
                value: payload.value ?? null,
                currency: payload.currency ?? null,
                next_action_text: payload.next_action_text ?? null,
                next_action_owner_id: payload.next_action_owner_id ?? null,
                next_action_due: payload.next_action_due ?? null,
                category: payload.category,
                source_reference: payload.source_reference ?? null,
                ...(canSetConfidential && confidential && !createdContract.confidential
                  ? { confidential: true }
                  : {}),
              }),
          )
        : await withRequestConcurrency({ idempotencyKey }, () => createContract(payload));
      step1Idempotency.clearKey();
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["workspace-summary"] }),
        queryClient.invalidateQueries({ queryKey: ["contracts"] }),
      ]);
      setCreatedContract(contract);
      setStep(2);
    } catch (err: unknown) {
      setStep1Error(formatApiError(err, "Failed to register contract."));
    } finally {
      submittingLockRef.current = false;
      setStep1Submitting(false);
    }
  }

  function handleFileSelect(file: File | null) {
    if (!file) {
      setSelectedFile(null);
      return;
    }
    const lowerName = file.name.toLowerCase();
    const allowedMime =
      file.type === "application/pdf" ||
      file.type ===
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
    const allowedExt = lowerName.endsWith(".pdf") || lowerName.endsWith(".docx");
    if (!allowedExt && !allowedMime) {
      setSelectedFile(null);
      setStep2Error("Only PDF or DOCX files are supported.");
      return;
    }
    if (file.size === 0) {
      setSelectedFile(null);
      setStep2Error("Selected file is empty (0 bytes).");
      return;
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      setSelectedFile(null);
      setStep2Error("File exceeds the 20 MB maximum limit.");
      return;
    }
    setStep2Error(null);
    setSelectedFile(file);
  }

  async function handleStep2Submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!createdContract || submittingLockRef.current) return;
    if (!selectedFile) {
      setStep2Error("Please choose a PDF or DOCX file, or click Skip.");
      return;
    }
    if (selectedFile.size === 0) {
      setStep2Error("Selected file is empty (0 bytes).");
      return;
    }
    if (selectedFile.size > MAX_UPLOAD_BYTES) {
      setStep2Error("File exceeds the 20 MB maximum limit.");
      return;
    }

    if (!versionStatus) {
      setVersionStatusError((prev) => prev ?? "Please select a version status.");
      return;
    }

    setStep2Error(null);
    submittingLockRef.current = true;
    setStep2Submitting(true);
    try {
      const params = {
        file: selectedFile,
        version_status: versionStatus,
        note: versionNote.trim() || undefined,
      };
      const idempotencyKey = step2Idempotency.getKeyFor({
        contractId: createdContract.id,
        fileName: selectedFile.name,
        fileSize: selectedFile.size,
        lastModified: selectedFile.lastModified,
        version_status: versionStatus,
        note: params.note,
        ifMatch: createdContract.version,
      });
      await withRequestConcurrency(
        { idempotencyKey, ifMatch: createdContract.version },
        () => uploadContractVersion(createdContract.id, params),
      );
      step2Idempotency.clearKey();
      const nextVer =
        getLastResponseVersion() ?? (createdContract.version ?? 1) + 1;
      setCreatedContract((prev) =>
        prev ? { ...prev, version: nextVer } : prev,
      );
      await queryClient.invalidateQueries({
        queryKey: ["contract-detail", createdContract.id],
      });
      setStep(3);
    } catch (err: unknown) {
      if (isStaleVersionError(err)) {
        void queryClient.invalidateQueries({
          queryKey: ["contract-detail", createdContract.id],
        });
      }
      setStep2Error(formatApiError(err, "Failed to upload document version."));
    } finally {
      submittingLockRef.current = false;
      setStep2Submitting(false);
    }
  }

  function addApproverRow() {
    setApprovers((prev) => [
      ...prev,
      {
        key: `row-${Date.now()}-${prev.length}`,
        approver_role: "LEGAL",
        approver_user_id: "",
        status: "PENDING",
        due_date: "",
      },
    ]);
  }

  function removeApproverRow(key: string) {
    setApprovers((prev) => prev.filter((row) => row.key !== key));
  }

  function updateApproverRow(
    key: string,
    patch: Partial<Omit<ApproverRowDraft, "key">>,
  ) {
    setApprovers((prev) =>
      prev.map((row) => (row.key === key ? { ...row, ...patch } : row)),
    );
  }

  async function handleStep3Submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!createdContract || submittingLockRef.current) return;

    const filled = approvers.filter((r) => r.approver_user_id !== "");
    const payload: ApprovalInput[] = filled.map((r, idx) => ({
      approver_user_id: r.approver_user_id,
      approver_role: r.approver_role,
      sequence: idx + 1,
      status: r.status,
      due_date: r.due_date || undefined,
    }));

    setStep3Error(null);
    submittingLockRef.current = true;
    setStep3Submitting(true);
    try {
      const idempotencyKey = step3Idempotency.getKeyFor({
        contractId: createdContract.id,
        payload,
        ifMatch: createdContract.version,
      });
      await withRequestConcurrency(
        { idempotencyKey, ifMatch: createdContract.version },
        () => replaceContractApprovers(createdContract.id, payload),
      );
      step3Idempotency.clearKey();
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["workspace-summary"] }),
        queryClient.invalidateQueries({ queryKey: ["contracts"] }),
        queryClient.invalidateQueries({
          queryKey: ["contract-detail", createdContract.id],
        }),
      ]);
      onComplete(createdContract.id);
    } catch (err: unknown) {
      if (isStaleVersionError(err)) {
        void queryClient.invalidateQueries({
          queryKey: ["contract-detail", createdContract.id],
        });
      }
      setStep3Error(formatApiError(err, "Failed to assign approvers."));
    } finally {
      submittingLockRef.current = false;
      setStep3Submitting(false);
    }
  }

  return (
    <div className="min-h-0 flex-1 overflow-y-auto p-4 sm:p-6">
      <div className="mx-auto max-w-4xl rounded-md border border-(--color-border) bg-(--color-card)">
        <WizardHeader step={step} createdContract={createdContract} />

        {/* Step 1: Contract Details */}
        {step === 1 && (
          <form onSubmit={handleStep1Submit} noValidate className="space-y-5 p-6">
            {step1Error && (
              <div
                role="alert"
                className="rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-4 py-2.5 text-xs font-medium text-(--color-danger-fg)"
              >
                {step1Error}
              </div>
            )}

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <label
                  htmlFor="c-title"
                  className="block text-xs font-semibold text-(--color-foreground)"
                >
                  Contract title *
                </label>
                <input
                  id="c-title"
                  type="text"
                  required
                  minLength={3}
                  maxLength={200}
                  value={title}
                  aria-invalid={Boolean(titleError)}
                  aria-describedby={titleError ? "c-title-error" : undefined}
                  onChange={(e) => {
                    const next = e.target.value;
                    setTitle(next);
                    if (titleError) {
                      setTitleError(
                        validateRequiredField(next, "Contract title", {
                          minLength: 3,
                        }),
                      );
                    }
                  }}
                  onBlur={() =>
                    setTitleError(
                      validateRequiredField(title, "Contract title", {
                        minLength: 3,
                      }),
                    )
                  }
                  placeholder="Apex IT Services – Support Renewal"
                  className={getFieldInputClass(Boolean(titleError))}
                />
                <FieldError id="c-title-error" message={titleError} />
              </div>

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
                    onClick={() => setShowSupplierModal(true)}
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
                  onChange={handleSupplierChange}
                  placeholder="Select active supplier..."
                  listboxLabel="Active suppliers"
                  emptyMessage="No matching suppliers found."
                  error={supplierError}
                  errorId="c-supplier-error"
                  required
                  clearError={() => setSupplierError(null)}
                  onInvalid={(reason) =>
                    setSupplierError(
                      reason === "empty"
                        ? "Please select an active supplier."
                        : "Please choose a valid supplier from the list.",
                    )
                  }
                />
                {supplierError && (
                  <p
                    id="c-supplier-error"
                    role="alert"
                    className="mt-1 text-xs font-medium text-(--color-destructive)"
                  >
                    {supplierError}
                  </p>
                )}
              </div>

              <div>
                <label
                  htmlFor="c-owner"
                  className="block text-xs font-semibold text-(--color-foreground)"
                >
                  Contract owner *
                </label>
                <SearchableSelect
                  id="c-owner"
                  value={ownerUserId}
                  options={ownerOptions}
                  onChange={setOwnerUserId}
                  placeholder="Select contract owner..."
                  listboxLabel="Contract owners"
                  emptyMessage="No matching users found."
                  error={ownerError}
                  errorId="c-owner-error"
                  required
                  clearError={() => setOwnerError(null)}
                  onInvalid={(reason) =>
                    setOwnerError(
                      reason === "empty"
                        ? "Please select a contract owner."
                        : "Please choose a valid contract owner from the list.",
                    )
                  }
                />
                {ownerError && (
                  <p
                    id="c-owner-error"
                    role="alert"
                    className="mt-1 text-xs font-medium text-(--color-destructive)"
                  >
                    {ownerError}
                  </p>
                )}
              </div>

              <div>
                <label
                  htmlFor="c-type"
                  className="block text-xs font-semibold text-(--color-foreground)"
                >
                  Contract type *
                </label>
                <SearchableSelect
                  id="c-type"
                  value={contractType}
                  options={CONTRACT_TYPE_OPTIONS}
                  onChange={(val) => setContractType(val as ContractType | "")}
                  placeholder="Select contract type..."
                  listboxLabel="Contract types"
                  emptyMessage="No matching contract types found."
                  error={contractTypeError}
                  errorId="c-type-error"
                  required
                  clearError={() => setContractTypeError(null)}
                  onInvalid={(reason) =>
                    setContractTypeError(
                      reason === "empty"
                        ? "Please select a contract type."
                        : "Please choose a valid contract type from the list.",
                    )
                  }
                />
                {contractTypeError && (
                  <p
                    id="c-type-error"
                    role="alert"
                    className="mt-1 text-xs font-medium text-(--color-destructive)"
                  >
                    {contractTypeError}
                  </p>
                )}
              </div>

              <div>
                <label
                  htmlFor="c-category"
                  className="block text-xs font-semibold text-(--color-foreground)"
                >
                  Contract category *
                </label>
                <SearchableSelect
                  id="c-category"
                  value={category}
                  options={CONTRACT_CATEGORY_OPTIONS}
                  onChange={(val) => {
                    setCategory(val as ContractCategory | "");
                    setCategoryTouched(true);
                  }}
                  placeholder="Select contract category..."
                  listboxLabel="Contract categories"
                  emptyMessage="No matching categories found."
                  error={categoryError}
                  errorId="c-category-error"
                  required
                  clearError={() => setCategoryError(null)}
                  onInvalid={(reason) =>
                    setCategoryError(
                      reason === "empty"
                        ? "Please select a contract category."
                        : "Please choose a valid category from the list.",
                    )
                  }
                />
                {categoryError ? (
                  <p
                    id="c-category-error"
                    role="alert"
                    className="mt-1 text-xs font-medium text-(--color-destructive)"
                  >
                    {categoryError}
                  </p>
                ) : (
                  <p className="mt-1 text-xs text-(--color-muted-foreground)">
                    Pre-filled from the supplier when it matches; you can change it.
                  </p>
                )}
              </div>

              <div className="sm:col-span-2">
                <label
                  htmlFor="c-source-ref"
                  className="block text-xs font-semibold text-(--color-foreground)"
                >
                  Legacy location (SharePoint, reference only)
                </label>
                <input
                  id="c-source-ref"
                  type="url"
                  inputMode="url"
                  maxLength={500}
                  value={sourceReference}
                  onChange={(e) => {
                    setSourceReference(e.target.value);
                    if (sourceReferenceError) setSourceReferenceError(null);
                  }}
                  onBlur={() =>
                    setSourceReferenceError(validateSourceReference(sourceReference))
                  }
                  placeholder="https://northstar.sharepoint.com/sites/procurement/contracts/..."
                  aria-invalid={Boolean(sourceReferenceError)}
                  aria-describedby={
                    sourceReferenceError ? "c-source-ref-error" : "c-source-ref-hint"
                  }
                  className={getFieldInputClass(Boolean(sourceReferenceError))}
                />
                {sourceReferenceError ? (
                  <p
                    id="c-source-ref-error"
                    role="alert"
                    className="mt-1 text-xs font-medium text-(--color-destructive)"
                  >
                    {sourceReferenceError}
                  </p>
                ) : (
                  <p
                    id="c-source-ref-hint"
                    className="mt-1 text-xs text-(--color-muted-foreground)"
                  >
                    Optional link to the old SharePoint folder. The controlled copy is the
                    document you upload in the next step.
                  </p>
                )}
              </div>

              {canSetConfidential && (
                <div className="sm:col-span-2">
                  <div className="flex items-start gap-2.5 rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-3 py-2.5">
                    <input
                      id="c-confidential"
                      type="checkbox"
                      checked={confidential}
                      onChange={(e) => setConfidential(e.target.checked)}
                      className="mt-0.5 h-4 w-4 cursor-pointer rounded border-(--color-border) accent-(--color-accent)"
                    />
                    <label htmlFor="c-confidential" className="cursor-pointer text-xs">
                      <span className="block font-semibold text-(--color-foreground)">
                        Confidential
                      </span>
                      <span className="mt-0.5 block text-(--color-muted-foreground)">
                        Restrict access to the owner, creator, assigned approvers, and Admin.
                      </span>
                    </label>
                  </div>
                </div>
              )}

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
                  onChange={(val) => setStatus(val as ContractStatus | "")}
                  placeholder="Select initial status..."
                  listboxLabel="Initial statuses"
                  emptyMessage="No matching statuses found."
                  error={statusError}
                  errorId="c-status-error"
                  required
                  clearError={() => setStatusError(null)}
                  onInvalid={(reason) =>
                    setStatusError(
                      reason === "empty"
                        ? "Please select an initial status."
                        : "Please choose a valid status from the list.",
                    )
                  }
                />
                {statusError && (
                  <p
                    id="c-status-error"
                    role="alert"
                    className="mt-1 text-xs font-medium text-(--color-destructive)"
                  >
                    {statusError}
                  </p>
                )}
              </div>

              <div>
                <label
                  htmlFor="c-start"
                  className="block text-xs font-semibold text-(--color-foreground)"
                >
                  Start date *
                </label>
                <input
                  id="c-start"
                  type="date"
                  required
                  value={startDate}
                  aria-invalid={Boolean(startDateError)}
                  aria-describedby={startDateError ? "c-start-error" : undefined}
                  onChange={(e) => {
                    const next = e.target.value;
                    setStartDate(next);
                    if (startDateError) {
                      setStartDateError(
                        validateRequiredField(next, "Start date"),
                      );
                    }
                    if (step1Error) setStep1Error(null);
                  }}
                  onBlur={() =>
                    setStartDateError(
                      validateRequiredField(startDate, "Start date"),
                    )
                  }
                  className={getFieldInputClass(Boolean(startDateError))}
                />
                <FieldError id="c-start-error" message={startDateError} />
              </div>

              <div>
                <label
                  htmlFor="c-expiry"
                  className="block text-xs font-semibold text-(--color-foreground)"
                >
                  Expiry date *
                </label>
                <input
                  id="c-expiry"
                  type="date"
                  required
                  value={expiryDate}
                  aria-invalid={Boolean(
                    expiryDateError || noticeCalc.dateRangeError,
                  )}
                  aria-describedby={
                    expiryDateError || noticeCalc.dateRangeError
                      ? "c-expiry-error"
                      : undefined
                  }
                  onChange={(e) => {
                    const next = e.target.value;
                    setExpiryDate(next);
                    if (expiryDateError) {
                      setExpiryDateError(
                        validateRequiredField(next, "Expiry date"),
                      );
                    }
                    if (step1Error) setStep1Error(null);
                  }}
                  onBlur={() =>
                    setExpiryDateError(
                      validateRequiredField(expiryDate, "Expiry date"),
                    )
                  }
                  className={getFieldInputClass(
                    Boolean(expiryDateError || noticeCalc.dateRangeError),
                  )}
                />
                <FieldError
                  id="c-expiry-error"
                  message={expiryDateError || noticeCalc.dateRangeError}
                />
              </div>

              <div>
                <label
                  htmlFor="c-notice"
                  className="block text-xs font-semibold text-(--color-foreground)"
                >
                  Notice period (days) *
                </label>
                <input
                  id="c-notice"
                  type="number"
                  required
                  min={0}
                  max={730}
                  value={noticePeriodDays}
                  aria-invalid={Boolean(noticePeriodError)}
                  aria-describedby={
                    noticePeriodError ? "c-notice-error" : undefined
                  }
                  onChange={(e) => {
                    const next = e.target.value;
                    setNoticePeriodDays(next);
                    if (noticePeriodError) {
                      setNoticePeriodError(validateNoticePeriod(next));
                    }
                  }}
                  onBlur={() =>
                    setNoticePeriodError(validateNoticePeriod(noticePeriodDays))
                  }
                  className={getFieldInputClass(Boolean(noticePeriodError))}
                />
                <FieldError id="c-notice-error" message={noticePeriodError} />
              </div>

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
                        · Last day to give notice ({noticePeriodDays} days
                        before expiry)
                      </span>
                    </span>
                  ) : !startDate && !expiryDate ? (
                    <span>
                      Calculated as{" "}
                      <strong className="font-semibold text-(--color-foreground)">
                        Expiry date − Notice days
                      </strong>{" "}
                      once start &amp; expiry dates are set.
                    </span>
                  ) : !startDate ? (
                    <span>
                      Select a{" "}
                      <strong className="font-semibold text-(--color-foreground)">
                        Start date
                      </strong>{" "}
                      to validate the notice deadline (Expiry − Notice days).
                    </span>
                  ) : !expiryDate ? (
                    <span>
                      Select an{" "}
                      <strong className="font-semibold text-(--color-foreground)">
                        Expiry date
                      </strong>{" "}
                      to calculate (Expiry − Notice days).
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

              <div>
                <label
                  htmlFor="c-value"
                  className="block text-xs font-semibold text-(--color-foreground)"
                >
                  Contract value (optional)
                </label>
                <input
                  id="c-value"
                  type="number"
                  min={0}
                  step="0.01"
                  value={valueAmount}
                  onChange={(e) => setValueAmount(e.target.value)}
                  placeholder="185000"
                  className={getFieldInputClass(false)}
                />
              </div>

              <div>
                <label
                  htmlFor="c-currency"
                  className="block text-xs font-semibold text-(--color-foreground)"
                >
                  Currency (ISO 4217)
                </label>
                <input
                  id="c-currency"
                  type="text"
                  maxLength={3}
                  pattern="[A-Za-z]{3}"
                  value={currency}
                  onChange={(e) => setCurrency(e.target.value.toUpperCase())}
                  placeholder="EUR"
                  className={getFieldInputClass(
                    false,
                    "mt-1 h-9.5 w-full rounded-sm border bg-(--color-card) px-3 text-sm uppercase text-(--color-foreground) placeholder:text-(--color-muted-foreground) focus:outline-2 focus:outline-offset-0",
                  )}
                />
              </div>
            </div>

            <div className="border-t border-(--color-border) pt-4">
              <h2 className="text-xs font-bold uppercase tracking-wider text-(--color-muted-foreground)">
                Next Action (optional)
              </h2>
              <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div className="sm:col-span-3">
                  <label
                    htmlFor="c-next-text"
                    className="block text-xs font-semibold text-(--color-foreground)"
                  >
                    Next action description
                  </label>
                  <input
                    id="c-next-text"
                    type="text"
                    maxLength={300}
                    value={nextActionText}
                    onChange={(e) => setNextActionText(e.target.value)}
                    placeholder="Finance pricing confirmation"
                    className={getFieldInputClass(false)}
                  />
                </div>
                <div>
                  <label
                    htmlFor="c-next-owner"
                    className="block text-xs font-semibold text-(--color-foreground)"
                  >
                    Next action owner
                  </label>
                  <SearchableSelect
                    id="c-next-owner"
                    value={nextActionOwnerId}
                    options={nextActionOwnerOptions}
                    onChange={setNextActionOwnerId}
                    placeholder="None"
                    listboxLabel="Next action owners"
                    emptyMessage="No matching users found."
                    error={nextActionOwnerError}
                    errorId="c-next-owner-error"
                    allowEmpty
                    clearError={() => setNextActionOwnerError(null)}
                    onInvalid={(_, raw) => {
                      if (raw.trim()) {
                        setNextActionOwnerError(
                          "Please choose a valid user or None.",
                        );
                      }
                    }}
                  />
                  {nextActionOwnerError && (
                    <p
                      id="c-next-owner-error"
                      role="alert"
                      className="mt-1 text-xs font-medium text-(--color-destructive)"
                    >
                      {nextActionOwnerError}
                    </p>
                  )}
                </div>
                <div>
                  <label
                    htmlFor="c-next-due"
                    className="block text-xs font-semibold text-(--color-foreground)"
                  >
                    Next action due
                  </label>
                  <input
                    id="c-next-due"
                    type="date"
                    value={nextActionDue}
                    onChange={(e) => setNextActionDue(e.target.value)}
                    className="mt-1 h-9.5 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-3 text-sm text-(--color-foreground)"
                  />
                </div>
              </div>
            </div>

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
                    onChange={(e) => {
                      setDuplicateAcknowledged(e.target.checked);
                      if (step1Error) setStep1Error(null);
                    }}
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
                  ? createdContract
                    ? "Saving changes..."
                    : "Creating contract..."
                  : createdContract
                    ? "Save changes & Continue to Document"
                    : "Save & Continue to Document"}
              </button>
            </div>
          </form>
        )}

        {/* Step 2: Initial Document Upload */}
        {step === 2 && createdContract && (
          <Step2VersionUpload
            createdContract={createdContract}
            step2Error={step2Error}
            selectedFile={selectedFile}
            isDraggingFile={isDraggingFile}
            setIsDraggingFile={setIsDraggingFile}
            handleFileSelect={handleFileSelect}
            versionStatus={versionStatus}
            setVersionStatus={setVersionStatus}
            versionStatusError={versionStatusError}
            setVersionStatusError={setVersionStatusError}
            versionNote={versionNote}
            setVersionNote={setVersionNote}
            step2Submitting={step2Submitting}
            onSubmit={handleStep2Submit}
            onSkip={() => setStep(3)}
            onBack={isResume ? undefined : () => setStep(1)}
          />
        )}

        {/* Step 3: Assign Approvers */}
        {step === 3 && createdContract && (
          <Step3ApproversReview
            createdContract={createdContract}
            step3Error={step3Error}
            approvers={approvers}
            allUsers={allUsers}
            step3Submitting={step3Submitting}
            updateApproverRow={updateApproverRow}
            removeApproverRow={removeApproverRow}
            addApproverRow={addApproverRow}
            onSubmit={handleStep3Submit}
            onFinishWithoutApprovers={() => onComplete(createdContract.id)}
            onBack={() => setStep(2)}
          />
        )}
      </div>

      {showSupplierModal && (
        <QuickSupplierModal
          onClose={() => setShowSupplierModal(false)}
          onSaved={handleSupplierCreated}
        />
      )}
    </div>
  );
}

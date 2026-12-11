import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import {
  assignReviewSteps,
  createContract,
  createReviewCycle,
  fetchDuplicateCandidates,
  updateContract,
  fetchSuppliers,
  fetchUserLookup,
  getLastResponseVersion,
  uploadContractVersion,
  withRequestConcurrency,
  type ContractDetail,
  type ContractStatus,
  type ReviewStepInput,
  type Supplier,
} from "../../../api";
import { isStaleVersionError, useStableIdempotencyKey } from "../../../utils/concurrency";
import { getCountryName } from "../../../utils/countries";
import {
  categoryFromSupplier,
  formatApiError,
  formatUserRole,
} from "../../../utils/format";
import { validateRequiredField } from "../../../utils/validation";
import { QuickSupplierModal } from "../../suppliers/QuickSupplierModal";
import {
  type SearchableSelectInvalidReason,
  type SearchableSelectOption,
} from "../../common/SearchableSelect";
import {
  validateContractForm,
  validateNoticePeriodDays,
  type ContractFormErrors,
  type ContractFormField,
  type ContractFormValues,
} from "../ContractDetailsForm";
import { Step1ContractDetails } from "./Step1ContractDetails";
import { Step2VersionUpload } from "./Step2VersionUpload";
import { Step3ApproversReview } from "./Step3ApproversReview";
import {
  MAX_UPLOAD_BYTES,
  calculateNoticeDeadline,
  type ApproverRowDraft,
  type CreateContractWizardProps,
  type Step,
  validateSourceReference,
} from "./types";
import { WizardHeader } from "./WizardHeader";

const INITIAL_STEP1_VALUES: ContractFormValues = {
  title: "",
  owner_user_id: "",
  contract_type: "SERVICES",
  category: "",
  start_date: "",
  effective_date: "",
  expiry_date: "",
  notice_period_days: "60",
  value: "",
  currency: "EUR",
  uplift: "",
  auto_renewal: false,
  next_action_text: "",
  next_action_owner_id: "",
  next_action_due: "",
  source_reference: "",
  confidential: false,
};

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
  const [step1Values, setStep1Values] = useState<ContractFormValues>(INITIAL_STEP1_VALUES);
  const [step1FieldErrors, setStep1FieldErrors] = useState<ContractFormErrors>({});
  const [debouncedTitle, setDebouncedTitle] = useState("");
  const [duplicateAcknowledged, setDuplicateAcknowledged] = useState(false);
  const [supplierId, setSupplierId] = useState("");
  const [recentSupplier, setRecentSupplier] = useState<Supplier | null>(null);
  const [supplierError, setSupplierError] = useState<string | null>(null);
  // Once the user picks a category themselves, a supplier change no longer overrides it.
  const [categoryTouched, setCategoryTouched] = useState(false);
  const [status, setStatus] = useState<ContractStatus | "">("DRAFT");
  const [statusError, setStatusError] = useState<string | null>(null);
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
    resumeContract?.current_cycle && resumeContract.current_cycle.steps.length > 0
      ? [...resumeContract.current_cycle.steps]
          .sort((a, b) => a.sequence - b.sequence)
          .map((s) => ({
            key: s.id,
            approver_role: s.role,
            approver_user_id: s.reviewer_user_id,
            due_date: s.due_date ?? "",
          }))
      : [
          {
            key: "row-1",
            approver_role: "LEGAL",
            approver_user_id: "",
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
    queryFn: () => fetchUserLookup(),
  });

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedTitle(step1Values.title.trim()), 400);
    return () => clearTimeout(timer);
  }, [step1Values.title]);

  // Warn-only duplicate check (Q14, Q34) – only while creating, never when re-saving.
  const duplicatesQuery = useQuery({
    queryKey: ["duplicate-check", supplierId, step1Values.contract_type, debouncedTitle],
    queryFn: () =>
      fetchDuplicateCandidates({
        supplierId,
        contractType: step1Values.contract_type || undefined,
        title: debouncedTitle,
      }),
    enabled: Boolean(supplierId) && Boolean(step1Values.contract_type) && createdContract === null,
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
        step1Values.start_date,
        step1Values.expiry_date,
        Number(step1Values.notice_period_days || 0),
      ),
    [step1Values.start_date, step1Values.expiry_date, step1Values.notice_period_days],
  );

  function applySupplierCategory(supplier: Supplier | undefined) {
    if (categoryTouched || !supplier) return;
    const derived = categoryFromSupplier(supplier.category);
    if (derived) {
      setStep1Values((prev) => ({ ...prev, category: derived }));
      setStep1FieldErrors((prev) => ({ ...prev, category: undefined }));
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

  function validateStep1Field(field: ContractFormField, value: string): string | undefined {
    switch (field) {
      case "title":
        return validateRequiredField(value, "Contract title", { minLength: 3 }) ?? undefined;
      case "start_date":
        return validateRequiredField(value, "Start date") ?? undefined;
      case "expiry_date":
        return validateRequiredField(value, "Expiry date") ?? undefined;
      case "notice_period_days":
        return validateNoticePeriodDays(value) ?? undefined;
      case "source_reference":
        return validateSourceReference(value) ?? undefined;
      default:
        return undefined;
    }
  }

  function handleStep1Change<K extends ContractFormField>(
    field: K,
    value: ContractFormValues[K],
  ) {
    setStep1Values((prev) => ({ ...prev, [field]: value }));
    if (field === "category") {
      setCategoryTouched(true);
    }
    if (
      (field === "title" ||
        field === "start_date" ||
        field === "expiry_date" ||
        field === "notice_period_days") &&
      step1FieldErrors[field]
    ) {
      setStep1FieldErrors((prev) => ({
        ...prev,
        [field]: validateStep1Field(field, String(value)),
      }));
    } else if (field === "source_reference" && step1FieldErrors.source_reference) {
      setStep1FieldErrors((prev) => ({ ...prev, source_reference: undefined }));
    }
    if ((field === "start_date" || field === "expiry_date") && step1Error) {
      setStep1Error(null);
    }
  }

  function handleStep1Blur(field: ContractFormField) {
    const err = validateStep1Field(field, String(step1Values[field]));
    setStep1FieldErrors((prev) => ({ ...prev, [field]: err }));
  }

  function handleStep1InvalidSelect(
    field: "owner_user_id" | "contract_type" | "category" | "next_action_owner_id",
    reason: SearchableSelectInvalidReason,
    raw: string,
  ) {
    if (field === "next_action_owner_id") {
      if (raw.trim()) {
        setStep1FieldErrors((prev) => ({
          ...prev,
          next_action_owner_id: "Please choose a valid user or None.",
        }));
      }
      return;
    }
    const messages: Record<"owner_user_id" | "contract_type" | "category", [string, string]> = {
      owner_user_id: [
        "Please select a contract owner.",
        "Please choose a valid contract owner from the list.",
      ],
      contract_type: [
        "Please select a contract type.",
        "Please choose a valid contract type from the list.",
      ],
      category: [
        "Please select a contract category.",
        "Please choose a valid category from the list.",
      ],
    };
    const [emptyMsg, nomatchMsg] = messages[field];
    setStep1FieldErrors((prev) => ({
      ...prev,
      [field]: reason === "empty" ? emptyMsg : nomatchMsg,
    }));
  }

  async function handleStep1Submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (submittingLockRef.current) return;

    const validated = validateContractForm(step1Values, {
      requireCategory: true,
      validateValueAndCurrency: false,
    });
    const nextFieldErrors: ContractFormErrors = {
      ...validated,
      owner_user_id: step1Values.owner_user_id
        ? undefined
        : (step1FieldErrors.owner_user_id ?? validated.owner_user_id),
      contract_type: step1Values.contract_type
        ? undefined
        : (step1FieldErrors.contract_type ?? validated.contract_type),
      category: step1Values.category
        ? undefined
        : (step1FieldErrors.category ?? validated.category),
      next_action_owner_id: step1FieldErrors.next_action_owner_id,
    };
    const nextSupplierErr = supplierId
      ? null
      : (supplierError ?? "Please select an active supplier.");
    const nextStatusErr = status
      ? null
      : (statusError ?? "Please select an initial status.");

    setStep1FieldErrors(nextFieldErrors);
    setSupplierError(nextSupplierErr);
    setStatusError(nextStatusErr);

    if (
      Object.values(nextFieldErrors).some(Boolean) ||
      nextSupplierErr ||
      nextStatusErr
    ) {
      return;
    }
    if (
      !supplierId ||
      !step1Values.owner_user_id ||
      !step1Values.contract_type ||
      !status ||
      !step1Values.category
    ) {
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
        step1Values.value.trim() !== "" ? Number(step1Values.value) : undefined;
      const payload = {
        title: step1Values.title.trim(),
        supplier_id: supplierId,
        owner_user_id: step1Values.owner_user_id,
        contract_type: step1Values.contract_type,
        status,
        start_date: step1Values.start_date,
        expiry_date: step1Values.expiry_date,
        notice_period_days: Number(step1Values.notice_period_days),
        value: parsedValue,
        currency:
          parsedValue !== undefined && step1Values.currency.trim()
            ? step1Values.currency.trim().toUpperCase()
            : undefined,
        uplift: step1Values.uplift.trim() || undefined,
        auto_renewal: step1Values.auto_renewal,
        next_action_text: step1Values.next_action_text.trim() || undefined,
        next_action_owner_id: step1Values.next_action_owner_id || undefined,
        next_action_due: step1Values.next_action_due || undefined,
        category: step1Values.category,
        source_reference: step1Values.source_reference.trim() || undefined,
        ...(canSetConfidential && step1Values.confidential ? { confidential: true } : {}),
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
                uplift: payload.uplift ?? null,
                auto_renewal: payload.auto_renewal,
                next_action_text: payload.next_action_text ?? null,
                next_action_owner_id: payload.next_action_owner_id ?? null,
                next_action_due: payload.next_action_due ?? null,
                category: payload.category,
                source_reference: payload.source_reference ?? null,
                ...(canSetConfidential &&
                step1Values.confidential &&
                !createdContract.confidential
                  ? { confidential: true }
                  : {}),
              }),
          )
        : await withRequestConcurrency({ idempotencyKey }, () => createContract(payload));
      step1Idempotency.clearKey();
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["workspace-summary"] }),
        queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] }),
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
    if (filled.length === 0) {
      setStep3Error("Select at least one reviewer or click Finish without reviewers.");
      return;
    }
    const stepsPayload: ReviewStepInput[] = filled.map((r, idx) => ({
      reviewer_user_id: r.approver_user_id,
      role: r.approver_role,
      sequence: idx + 1,
      due_date: r.due_date || null,
    }));

    setStep3Error(null);
    submittingLockRef.current = true;
    setStep3Submitting(true);
    try {
      let cycle = createdContract.current_cycle;
      if (!cycle) {
        const openKey = step3Idempotency.getKeyFor({
          op: "open",
          contractId: createdContract.id,
        });
        cycle = await withRequestConcurrency(
          { idempotencyKey: openKey },
          () =>
            createReviewCycle({
              contract_id: createdContract.id,
              purpose: "INITIAL_APPROVAL",
            }),
        );
      }
      const assignKey = step3Idempotency.getKeyFor({
        op: "assign",
        cycleId: cycle.id,
        version: cycle.version,
        stepsPayload,
      });
      await withRequestConcurrency(
        { idempotencyKey: assignKey, ifMatch: cycle.version },
        () => assignReviewSteps(cycle.id, stepsPayload, cycle.version),
      );
      step3Idempotency.clearKey();
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["workspace-summary"] }),
        queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] }),
        queryClient.invalidateQueries({ queryKey: ["contracts"] }),
        queryClient.invalidateQueries({
          queryKey: ["contract-detail", createdContract.id],
        }),
        queryClient.invalidateQueries({
          queryKey: ["contract-readiness", createdContract.id],
        }),
      ]);
      onComplete(createdContract.id);
    } catch (err: unknown) {
      if (isStaleVersionError(err)) {
        void queryClient.invalidateQueries({
          queryKey: ["contract-detail", createdContract.id],
        });
      }
      setStep3Error(formatApiError(err, "Failed to assign reviewers."));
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
          <Step1ContractDetails
            values={step1Values}
            errors={{
              ...step1FieldErrors,
              expiry_date:
                step1FieldErrors.expiry_date ||
                noticeCalc.dateRangeError ||
                undefined,
            }}
            onChange={handleStep1Change}
            onBlurField={handleStep1Blur}
            onClearError={(field) =>
              setStep1FieldErrors((prev) => ({ ...prev, [field]: undefined }))
            }
            onInvalidSelect={handleStep1InvalidSelect}
            supplierId={supplierId}
            supplierError={supplierError}
            supplierOptions={supplierOptions}
            onSupplierChange={handleSupplierChange}
            onClearSupplierError={() => setSupplierError(null)}
            onInvalidSupplier={(reason) =>
              setSupplierError(
                reason === "empty"
                  ? "Please select an active supplier."
                  : "Please choose a valid supplier from the list.",
              )
            }
            onOpenNewSupplier={() => setShowSupplierModal(true)}
            status={status}
            statusError={statusError}
            onStatusChange={setStatus}
            onClearStatusError={() => setStatusError(null)}
            onInvalidStatus={(reason) =>
              setStatusError(
                reason === "empty"
                  ? "Please select an initial status."
                  : "Please choose a valid status from the list.",
              )
            }
            ownerOptions={ownerOptions}
            nextActionOwnerOptions={nextActionOwnerOptions}
            canSetConfidential={canSetConfidential}
            noticeCalc={noticeCalc}
            duplicateCandidates={duplicateCandidates}
            duplicateAcknowledged={duplicateAcknowledged}
            onDuplicateAcknowledgedChange={(checked) => {
              setDuplicateAcknowledged(checked);
              if (step1Error) setStep1Error(null);
            }}
            step1Error={step1Error}
            step1Submitting={step1Submitting}
            isUpdatingExisting={createdContract !== null}
            onSubmit={handleStep1Submit}
            onCancel={onCancel}
          />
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

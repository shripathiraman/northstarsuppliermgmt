import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Check,
  FileUp,
  Plus,
  Trash2,
  UserPlus,
} from "lucide-react";
import { useMemo, useRef, useState, type FormEvent } from "react";
import {
  createContract,
  fetchSuppliers,
  fetchUsers,
  getLastResponseVersion,
  replaceContractApprovers,
  uploadContractVersion,
  withRequestConcurrency,
  type ApprovalInput,
  type ApproverRole,
  type AssignableApprovalStatus,
  type ContractDetail,
  type ContractStatus,
  type ContractType,
  type Supplier,
} from "../../api";
import { isStaleVersionError, useStableIdempotencyKey } from "../../utils/concurrency";
import { getCountryName } from "../../utils/countries";
import { formatApiError, formatDate, formatUserRole } from "../../utils/format";
import {
  getFieldInputClass,
  validateRequiredField,
} from "../../utils/validation";
import { FieldError } from "../common/FieldError";
import { QuickSupplierModal } from "../suppliers/QuickSupplierModal";
import {
  SearchableSelect,
  type SearchableSelectOption,
} from "../common/SearchableSelect";

const CONTRACT_TYPE_OPTIONS: readonly SearchableSelectOption[] = [
  { value: "SERVICES", label: "Services" },
  { value: "LICENCE", label: "Licence" },
  { value: "SLA", label: "SLA" },
  { value: "SUPPLY", label: "Supply" },
  { value: "OTHER", label: "Other" },
];

const CONTRACT_STATUS_OPTIONS: readonly SearchableSelectOption[] = [
  { value: "DRAFT", label: "Draft" },
  { value: "IN_REVIEW", label: "In review" },
];

const VERSION_STATUS_OPTIONS: readonly SearchableSelectOption[] = [
  { value: "DRAFT", label: "DRAFT (Working draft)" },
];

const APPROVER_ROLE_OPTIONS: readonly SearchableSelectOption[] = [
  { value: "PROCUREMENT", label: "Procurement" },
  { value: "LEGAL", label: "Legal" },
  { value: "FINANCE", label: "Finance" },
  { value: "SECURITY", label: "Security" },
];

const APPROVER_STATUS_OPTIONS: readonly SearchableSelectOption[] = [
  { value: "PENDING", label: "Pending" },
  { value: "IN_REVIEW", label: "In review" },
];

interface CreateContractWizardProps {
  onCancel: () => void;
  onComplete: (contractId: string) => void;
}

type Step = 1 | 2 | 3;

interface ApproverRowDraft {
  key: string;
  approver_role: ApproverRole;
  approver_user_id: string;
  status: AssignableApprovalStatus;
  due_date: string;
}

const MAX_UPLOAD_BYTES = 20 * 1024 * 1024;

function calculateNoticeDeadline(
  startDate: string,
  expiryDate: string,
  noticeDays: number,
): { deadline: string | null; error: string | null; dateRangeError: string | null } {
  if (!startDate || !expiryDate) {
    return { deadline: null, error: null, dateRangeError: null };
  }
  const start = new Date(`${startDate}T00:00:00Z`);
  const expiry = new Date(`${expiryDate}T00:00:00Z`);
  if (Number.isNaN(start.getTime()) || Number.isNaN(expiry.getTime())) {
    return { deadline: null, error: null, dateRangeError: null };
  }
  if (expiry <= start) {
    const msg = "Expiry date must be after start date.";
    return {
      deadline: null,
      error: msg,
      dateRangeError: msg,
    };
  }
  if (!Number.isFinite(noticeDays) || noticeDays < 0 || noticeDays > 730) {
    return {
      deadline: null,
      error: "Notice period must be between 0 and 730 days.",
      dateRangeError: null,
    };
  }
  const notice = new Date(expiry.getTime() - noticeDays * 86400000);
  if (notice < start) {
    return {
      deadline: null,
      error: "Calculated notice deadline cannot be before start date.",
      dateRangeError: null,
    };
  }
  return { deadline: notice.toISOString().slice(0, 10), error: null, dateRangeError: null };
}

export function CreateContractWizard({
  onCancel,
  onComplete,
}: CreateContractWizardProps) {
  const queryClient = useQueryClient();
  const [step, setStep] = useState<Step>(1);
  const [createdContract, setCreatedContract] = useState<ContractDetail | null>(
    null,
  );
  const [showSupplierModal, setShowSupplierModal] = useState(false);

  // Step 1 state
  const [title, setTitle] = useState("");
  const [titleError, setTitleError] = useState<string | null>(null);
  const [supplierId, setSupplierId] = useState("");
  const [recentSupplier, setRecentSupplier] = useState<Supplier | null>(null);
  const [supplierError, setSupplierError] = useState<string | null>(null);
  const [ownerUserId, setOwnerUserId] = useState("");
  const [ownerError, setOwnerError] = useState<string | null>(null);
  const [contractType, setContractType] = useState<ContractType | "">("SERVICES");
  const [contractTypeError, setContractTypeError] = useState<string | null>(null);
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
  const [approvers, setApprovers] = useState<ApproverRowDraft[]>([
    {
      key: "row-1",
      approver_role: "PROCUREMENT",
      approver_user_id: "",
      status: "PENDING",
      due_date: "",
    },
  ]);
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

  function handleSupplierCreated(supplier: Supplier) {
    setRecentSupplier(supplier);
    setSupplierId(supplier.id);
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
    if (submittingLockRef.current || createdContract) return;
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
    const nextStartErr = validateRequiredField(startDate, "Start date");
    const nextExpiryErr = validateRequiredField(expiryDate, "Expiry date");
    const nextNoticeErr = validateNoticePeriod(noticePeriodDays);

    setTitleError(nextTitleErr);
    setSupplierError(nextSupplierErr);
    setOwnerError(nextOwnerErr);
    setContractTypeError(nextTypeErr);
    setStatusError(nextStatusErr);
    setStartDateError(nextStartErr);
    setExpiryDateError(nextExpiryErr);
    setNoticePeriodError(nextNoticeErr);

    if (
      nextTitleErr ||
      nextSupplierErr ||
      nextOwnerErr ||
      nextTypeErr ||
      nextStatusErr ||
      nextActionOwnerError ||
      nextStartErr ||
      nextExpiryErr ||
      nextNoticeErr
    ) {
      return;
    }
    if (!supplierId || !ownerUserId || !contractType || !status) {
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
      };
      const idempotencyKey = step1Idempotency.getKeyFor(payload);
      const contract = await withRequestConcurrency({ idempotencyKey }, () =>
        createContract(payload),
      );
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

  const stepsMeta = [
    { num: 1 as Step, label: "Contract Details" },
    { num: 2 as Step, label: "Initial Document" },
    { num: 3 as Step, label: "Assign Approvers" },
  ];

  return (
    <div className="min-h-0 flex-1 overflow-y-auto p-6">
      <div className="mx-auto max-w-4xl rounded-xl border border-[#e4e7ec] bg-white shadow-xs">
        {/* Wizard Header + Stepper */}
        <div className="border-b border-[#e4e7ec] px-6 py-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h1 className="text-xl font-bold text-[#1c2333]">
                Contract Creation
              </h1>
              <p className="mt-0.5 text-xs text-[#667085]">
                Create a supplier agreement, upload the initial document, and
                assign reviewers.
              </p>
            </div>
            {createdContract && (
              <span className="rounded-full bg-[#e6f4ee] px-3 py-1 text-xs font-semibold text-[#0b6e4f]">
                {createdContract.contract_ref} created
              </span>
            )}
          </div>

          <ol className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-3">
            {stepsMeta.map((item) => {
              const isDone = step > item.num;
              const isCurrent = step === item.num;
              return (
                <li
                  key={item.num}
                  className={`flex items-center gap-2.5 rounded-lg border px-3.5 py-2.5 text-xs font-semibold ${
                    isCurrent
                      ? "border-[#1d4ed8] bg-[#f0f5ff] text-[#1d4ed8]"
                      : isDone
                        ? "border-[#0b6e4f]/30 bg-[#e6f4ee] text-[#0b6e4f]"
                        : "border-[#e4e7ec] bg-[#fafbfc] text-[#667085]"
                  }`}
                >
                  <span
                    className={`grid h-5 w-5 shrink-0 place-items-center rounded-full text-[11px] font-bold ${
                      isCurrent
                        ? "bg-[#1d4ed8] text-white"
                        : isDone
                          ? "bg-[#0b6e4f] text-white"
                          : "bg-[#e4e7ec] text-[#475467]"
                    }`}
                  >
                    {isDone ? <Check className="h-3 w-3" /> : item.num}
                  </span>
                  <span>{item.label}</span>
                </li>
              );
            })}
          </ol>
        </div>

        {/* Step 1: Contract Details */}
        {step === 1 && (
          <form onSubmit={handleStep1Submit} noValidate className="space-y-5 p-6">
            {step1Error && (
              <div
                role="alert"
                className="rounded-lg bg-[#fdecea] px-4 py-2.5 text-xs font-medium text-[#b42318]"
              >
                {step1Error}
              </div>
            )}

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <label
                  htmlFor="c-title"
                  className="block text-xs font-semibold text-[#1c2333]"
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
                    className="block text-xs font-semibold text-[#1c2333]"
                  >
                    Supplier (active) *
                  </label>
                  <button
                    type="button"
                    onClick={() => setShowSupplierModal(true)}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-[#1d4ed8] hover:underline"
                  >
                    <Plus className="h-3 w-3" aria-hidden="true" />
                    New supplier
                  </button>
                </div>
                <SearchableSelect
                  id="c-supplier"
                  value={supplierId}
                  options={supplierOptions}
                  onChange={setSupplierId}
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
                    className="mt-1 text-xs font-medium text-[#b42318]"
                  >
                    {supplierError}
                  </p>
                )}
              </div>

              <div>
                <label
                  htmlFor="c-owner"
                  className="block text-xs font-semibold text-[#1c2333]"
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
                    className="mt-1 text-xs font-medium text-[#b42318]"
                  >
                    {ownerError}
                  </p>
                )}
              </div>

              <div>
                <label
                  htmlFor="c-type"
                  className="block text-xs font-semibold text-[#1c2333]"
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
                    className="mt-1 text-xs font-medium text-[#b42318]"
                  >
                    {contractTypeError}
                  </p>
                )}
              </div>

              <div>
                <label
                  htmlFor="c-status"
                  className="block text-xs font-semibold text-[#1c2333]"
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
                    className="mt-1 text-xs font-medium text-[#b42318]"
                  >
                    {statusError}
                  </p>
                )}
              </div>

              <div>
                <label
                  htmlFor="c-start"
                  className="block text-xs font-semibold text-[#1c2333]"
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
                  className="block text-xs font-semibold text-[#1c2333]"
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
                  className="block text-xs font-semibold text-[#1c2333]"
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
                <span className="block text-xs font-semibold text-[#1c2333]">
                  Notice deadline (auto-calculated)
                </span>
                <div
                  className={`mt-1 flex min-h-9.5 items-center rounded-lg border px-3 py-1.5 text-xs ${
                    noticeCalc.error
                      ? "border-[#f5c2bd] bg-[#fff8f7] text-[#b42318]"
                      : noticeCalc.deadline
                        ? "border-[#d6e2ff] bg-[#f3f7ff] text-[#1c2333]"
                        : "border-[#e4e7ec] bg-[#fafbfc] text-[#475467]"
                  }`}
                >
                  {noticeCalc.error ? (
                    <span className="font-medium">{noticeCalc.error}</span>
                  ) : noticeCalc.deadline ? (
                    <span>
                      <strong className="text-sm font-semibold text-[#14213d]">
                        {formatDate(noticeCalc.deadline)}
                      </strong>{" "}
                      <span className="text-[#475467]">
                        · Last day to give notice ({noticePeriodDays} days
                        before expiry)
                      </span>
                    </span>
                  ) : !startDate && !expiryDate ? (
                    <span>
                      Calculated as{" "}
                      <strong className="font-semibold text-[#1c2333]">
                        Expiry date − Notice days
                      </strong>{" "}
                      once start &amp; expiry dates are set.
                    </span>
                  ) : !startDate ? (
                    <span>
                      Select a{" "}
                      <strong className="font-semibold text-[#1c2333]">
                        Start date
                      </strong>{" "}
                      to validate the notice deadline (Expiry − Notice days).
                    </span>
                  ) : !expiryDate ? (
                    <span>
                      Select an{" "}
                      <strong className="font-semibold text-[#1c2333]">
                        Expiry date
                      </strong>{" "}
                      to calculate (Expiry − Notice days).
                    </span>
                  ) : (
                    <span>
                      Enter{" "}
                      <strong className="font-semibold text-[#1c2333]">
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
                  className="block text-xs font-semibold text-[#1c2333]"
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
                  className="mt-1 h-9.5 w-full rounded-lg border border-[#d0d5dd] px-3 text-sm focus:border-[#1d4ed8] focus:outline-2 focus:outline-[#1d4ed8]/25"
                />
              </div>

              <div>
                <label
                  htmlFor="c-currency"
                  className="block text-xs font-semibold text-[#1c2333]"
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
                  className="mt-1 h-9.5 w-full rounded-lg border border-[#d0d5dd] px-3 text-sm uppercase focus:border-[#1d4ed8] focus:outline-2 focus:outline-[#1d4ed8]/25"
                />
              </div>
            </div>

            <div className="border-t border-[#e4e7ec] pt-4">
              <h2 className="text-xs font-bold uppercase tracking-wider text-[#667085]">
                Next Action (optional)
              </h2>
              <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div className="sm:col-span-3">
                  <label
                    htmlFor="c-next-text"
                    className="block text-xs font-semibold text-[#1c2333]"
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
                    className="mt-1 h-9.5 w-full rounded-lg border border-[#d0d5dd] px-3 text-sm focus:border-[#1d4ed8] focus:outline-2 focus:outline-[#1d4ed8]/25"
                  />
                </div>
                <div>
                  <label
                    htmlFor="c-next-owner"
                    className="block text-xs font-semibold text-[#1c2333]"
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
                      className="mt-1 text-xs font-medium text-[#b42318]"
                    >
                      {nextActionOwnerError}
                    </p>
                  )}
                </div>
                <div>
                  <label
                    htmlFor="c-next-due"
                    className="block text-xs font-semibold text-[#1c2333]"
                  >
                    Next action due
                  </label>
                  <input
                    id="c-next-due"
                    type="date"
                    value={nextActionDue}
                    onChange={(e) => setNextActionDue(e.target.value)}
                    className="mt-1 h-9.5 w-full rounded-lg border border-[#d0d5dd] px-3 text-sm"
                  />
                </div>
              </div>
            </div>

            <div className="flex justify-end gap-3 border-t border-[#e4e7ec] pt-4">
              <button
                type="button"
                onClick={onCancel}
                className="h-9.5 rounded-lg border border-[#e4e7ec] bg-white px-4 text-xs font-semibold text-[#475467] hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={step1Submitting}
                className="h-9.5 rounded-lg bg-[#14213d] px-5 text-xs font-semibold text-white hover:bg-[#1f2f52] disabled:opacity-60"
              >
                {step1Submitting
                  ? "Creating contract..."
                  : "Save & Continue to Document"}
              </button>
            </div>
          </form>
        )}

        {/* Step 2: Initial Document Upload */}
        {step === 2 && createdContract && (
          <form onSubmit={handleStep2Submit} className="space-y-5 p-6">
            <div className="rounded-lg border border-[#d6e2ff] bg-[#f3f7ff] px-4 py-3 text-xs text-[#1c2333]">
              <strong>{createdContract.contract_ref}</strong> ·{" "}
              {createdContract.title} · Notice deadline{" "}
              <strong>{formatDate(createdContract.notice_deadline)}</strong>
            </div>

            {step2Error && (
              <div
                role="alert"
                className="rounded-lg bg-[#fdecea] px-4 py-2.5 text-xs font-medium text-[#b42318]"
              >
                {step2Error}
              </div>
            )}

            <div>
              <label
                htmlFor="v-file"
                className="block text-xs font-semibold text-[#1c2333]"
              >
                Contract document (PDF or DOCX, max 20 MB)
              </label>
              <div
                aria-label="Contract document drop zone"
                onDragEnter={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                  setIsDraggingFile(true);
                }}
                onDragOver={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                  if (!isDraggingFile) setIsDraggingFile(true);
                }}
                onDragLeave={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                  const next = e.relatedTarget as Node | null;
                  if (!next || !e.currentTarget.contains(next)) {
                    setIsDraggingFile(false);
                  }
                }}
                onDrop={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                  setIsDraggingFile(false);
                  const dropped = e.dataTransfer.files?.[0] ?? null;
                  handleFileSelect(dropped);
                }}
                className={`mt-2 flex flex-col items-center justify-center rounded-xl border-2 border-dashed p-6 text-center transition-colors ${
                  isDraggingFile
                    ? "border-[#1d4ed8] bg-[#eff4ff]"
                    : "border-[#d0d5dd] bg-[#fafbfc]"
                }`}
              >
                <FileUp
                  className={`mb-2 h-8 w-8 ${
                    isDraggingFile ? "text-[#1d4ed8]" : "text-[#667085]"
                  }`}
                  aria-hidden="true"
                />
                <p className="mb-3 text-xs font-medium text-[#475467]">
                  {isDraggingFile
                    ? "Drop PDF or DOCX file here to attach"
                    : "Drag and drop a PDF or DOCX file here, or choose a file"}
                </p>
                <input
                  id="v-file"
                  type="file"
                  accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                  onChange={(e) =>
                    handleFileSelect(e.target.files?.[0] ?? null)
                  }
                  className="text-xs text-[#475467] file:mr-3 file:rounded-lg file:border-0 file:bg-[#14213d] file:px-3.5 file:py-1.5 file:text-xs file:font-semibold file:text-white hover:file:bg-[#1f2f52]"
                />
                {selectedFile && (
                  <div className="mt-2.5 flex items-center gap-2 text-xs font-medium text-[#0b6e4f]">
                    <span>
                      Selected: {selectedFile.name} (
                      {(selectedFile.size / 1024).toFixed(1)} KB)
                    </span>
                    <button
                      type="button"
                      onClick={() => handleFileSelect(null)}
                      className="rounded border border-[#d0d5dd] bg-white px-2 py-0.5 text-[11px] font-semibold text-[#475467] hover:bg-slate-50"
                    >
                      Remove
                    </button>
                  </div>
                )}
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="v-status"
                  className="block text-xs font-semibold text-[#1c2333]"
                >
                  Version status
                </label>
                <SearchableSelect
                  id="v-status"
                  value={versionStatus}
                  options={VERSION_STATUS_OPTIONS}
                  onChange={(val) =>
                    setVersionStatus(val as "DRAFT" | "")
                  }
                  placeholder="Select version status..."
                  listboxLabel="Version statuses"
                  emptyMessage="No matching version statuses found."
                  error={versionStatusError}
                  errorId="v-status-error"
                  required
                  clearError={() => setVersionStatusError(null)}
                  onInvalid={(reason) =>
                    setVersionStatusError(
                      reason === "empty"
                        ? "Please select a version status."
                        : "Please choose a valid version status from the list.",
                    )
                  }
                />
                {versionStatusError && (
                  <p
                    id="v-status-error"
                    role="alert"
                    className="mt-1 text-xs font-medium text-[#b42318]"
                  >
                    {versionStatusError}
                  </p>
                )}
              </div>

              <div>
                <label
                  htmlFor="v-note"
                  className="block text-xs font-semibold text-[#1c2333]"
                >
                  Upload note (optional)
                </label>
                <input
                  id="v-note"
                  type="text"
                  maxLength={500}
                  value={versionNote}
                  onChange={(e) => setVersionNote(e.target.value)}
                  placeholder="Initial signed or review copy"
                  className="mt-1 h-9.5 w-full rounded-lg border border-[#d0d5dd] px-3 text-sm"
                />
              </div>
            </div>

            <div className="flex justify-between gap-3 border-t border-[#e4e7ec] pt-4">
              <button
                type="button"
                onClick={() => setStep(3)}
                className="h-9.5 rounded-lg border border-[#e4e7ec] bg-white px-4 text-xs font-semibold text-[#475467] hover:bg-slate-50"
              >
                Skip for now
              </button>
              <button
                type="submit"
                disabled={step2Submitting}
                className="h-9.5 rounded-lg bg-[#14213d] px-5 text-xs font-semibold text-white hover:bg-[#1f2f52] disabled:opacity-60"
              >
                {step2Submitting
                  ? "Uploading..."
                  : "Upload & Continue to Approvers"}
              </button>
            </div>
          </form>
        )}

        {/* Step 3: Assign Approvers */}
        {step === 3 && createdContract && (
          <form onSubmit={handleStep3Submit} className="space-y-5 p-6">
            <div className="flex items-start gap-2.5 rounded-lg border border-[#f7d7b4] bg-[#fffaf3] px-4 py-3 text-xs text-[#b54708]">
              <AlertTriangle
                className="mt-0.5 h-4 w-4 shrink-0"
                aria-hidden="true"
              />
              <div>
                Contract owner is <strong>{createdContract.owner.full_name}</strong>.
                Per <strong>BR-11 (No self-approval)</strong>, the owner is
                excluded from approver selection.
              </div>
            </div>

            {step3Error && (
              <div
                role="alert"
                className="rounded-lg bg-[#fdecea] px-4 py-2.5 text-xs font-medium text-[#b42318]"
              >
                {step3Error}
              </div>
            )}

            <div className="space-y-3">
              {approvers.map((row, idx) => {
                const takenByOtherRows = new Set(
                  approvers
                    .filter((other) => other.key !== row.key)
                    .map((other) => other.approver_user_id)
                    .filter(Boolean),
                );
                const eligibleUsers = allUsers.filter(
                  (u) =>
                    u.id !== createdContract.owner.id &&
                    !takenByOtherRows.has(u.id),
                );

                const eligibleUserOptions: SearchableSelectOption[] =
                  eligibleUsers.map((u) => ({
                    value: u.id,
                    label: `${u.full_name} (${formatUserRole(u.role)})`,
                    searchText: `${u.full_name} ${u.role} ${formatUserRole(u.role)}`,
                  }));

                return (
                  <div
                    key={row.key}
                    className="grid grid-cols-1 items-end gap-3 rounded-lg border border-[#e4e7ec] bg-[#fafbfc] p-3.5 sm:grid-cols-[90px_140px_1fr_130px_140px_36px]"
                  >
                    <div className="text-xs font-bold text-[#667085]">
                      Step #{idx + 1}
                    </div>

                    <div>
                      <label
                        htmlFor={`approver-role-${row.key}`}
                        className="block text-[11px] font-semibold text-[#475467]"
                      >
                        Role
                      </label>
                      <SearchableSelect
                        id={`approver-role-${row.key}`}
                        value={row.approver_role}
                        options={APPROVER_ROLE_OPTIONS}
                        onChange={(val) => {
                          if (val) {
                            updateApproverRow(row.key, {
                              approver_role: val as ApproverRole,
                            });
                          }
                        }}
                        placeholder="Select role..."
                        listboxLabel={`Approver ${idx + 1} roles`}
                        emptyMessage="No matching roles found."
                        compact
                      />
                    </div>

                    <div>
                      <label
                        htmlFor={`approver-user-${row.key}`}
                        className="block text-[11px] font-semibold text-[#475467]"
                      >
                        Approver
                      </label>
                      <SearchableSelect
                        id={`approver-user-${row.key}`}
                        value={row.approver_user_id}
                        options={eligibleUserOptions}
                        onChange={(val) =>
                          updateApproverRow(row.key, {
                            approver_user_id: val,
                          })
                        }
                        placeholder="Select user..."
                        listboxLabel={`Approver ${idx + 1} users`}
                        emptyMessage="No matching users found."
                        allowEmpty
                        compact
                      />
                    </div>

                    <div>
                      <label
                        htmlFor={`approver-status-${row.key}`}
                        className="block text-[11px] font-semibold text-[#475467]"
                      >
                        Status
                      </label>
                      <SearchableSelect
                        id={`approver-status-${row.key}`}
                        value={row.status}
                        options={APPROVER_STATUS_OPTIONS}
                        onChange={(val) => {
                          if (val) {
                            updateApproverRow(row.key, {
                              status: val as AssignableApprovalStatus,
                            });
                          }
                        }}
                        placeholder="Select status..."
                        listboxLabel={`Approver ${idx + 1} statuses`}
                        emptyMessage="No matching statuses found."
                        compact
                      />
                    </div>

                    <div>
                      <label
                        htmlFor={`approver-due-${row.key}`}
                        className="block text-[11px] font-semibold text-[#475467]"
                      >
                        Due date
                      </label>
                      <input
                        id={`approver-due-${row.key}`}
                        type="date"
                        value={row.due_date}
                        onChange={(e) =>
                          updateApproverRow(row.key, {
                            due_date: e.target.value,
                          })
                        }
                        className="mt-1 h-9 w-full rounded-lg border border-[#d0d5dd] bg-white px-2 text-xs"
                      />
                    </div>

                    <button
                      type="button"
                      onClick={() => removeApproverRow(row.key)}
                      aria-label={`Remove approver row ${idx + 1}`}
                      className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-[#e4e7ec] bg-white text-[#667085] hover:bg-[#fdecea] hover:text-[#b42318]"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                  </div>
                );
              })}

              <button
                type="button"
                onClick={addApproverRow}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#d0d5dd] bg-white px-3.5 py-2 text-xs font-semibold text-[#1c2333] hover:bg-slate-50"
              >
                <UserPlus className="h-3.5 w-3.5" aria-hidden="true" />
                Add approver
              </button>
            </div>

            <div className="flex justify-between gap-3 border-t border-[#e4e7ec] pt-4">
              <button
                type="button"
                onClick={() => onComplete(createdContract.id)}
                className="h-9.5 rounded-lg border border-[#e4e7ec] bg-white px-4 text-xs font-semibold text-[#475467] hover:bg-slate-50"
              >
                Finish without approvers
              </button>
              <button
                type="submit"
                disabled={step3Submitting}
                className="h-9.5 rounded-lg bg-[#0b6e4f] px-5 text-xs font-semibold text-white hover:bg-[#09593f] disabled:opacity-60"
              >
                {step3Submitting
                  ? "Saving approvers..."
                  : "Save Approvers & Open in Workspace"}
              </button>
            </div>
          </form>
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

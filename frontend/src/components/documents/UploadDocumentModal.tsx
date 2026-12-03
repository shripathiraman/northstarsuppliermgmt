import { useMutation } from "@tanstack/react-query";
import { AlertTriangle, FileUp, Upload } from "lucide-react";
import { useRef, useState, type DragEvent, type FormEvent } from "react";
import {
  ApiError,
  CONTRACT_DOC_TYPES,
  DOCUMENT_TYPE_LABELS,
  EXPIRY_REQUIRED_DOC_TYPES,
  LIBRARY_DOC_TYPES,
  SUPPLIER_DOC_TYPES,
  createDocument,
  updateDocument,
  uploadDocumentVersion,
  type DocumentListItem,
  type DocumentOwnerType,
  type DocumentType,
} from "../../api";
import { FieldError } from "../common/FieldError";
import { ModalShell } from "../common/ModalShell";

interface UploadDocumentModalProps {
  mode: "create" | "new-version";
  ownerType: DocumentOwnerType;
  contractId?: string;
  supplierId?: string;
  existingDocument?: DocumentListItem;
  onClose: () => void;
  onSuccess: () => void;
}

export function UploadDocumentModal({
  mode,
  ownerType,
  contractId,
  supplierId,
  existingDocument,
  onClose,
  onSuccess,
}: UploadDocumentModalProps) {
  const allowedTypes: DocumentType[] =
    ownerType === "CONTRACT"
      ? CONTRACT_DOC_TYPES
      : ownerType === "SUPPLIER"
        ? SUPPLIER_DOC_TYPES
        : LIBRARY_DOC_TYPES;

  const [docType, setDocType] = useState<DocumentType>(allowedTypes[0]);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [expiryDate, setExpiryDate] = useState(existingDocument?.expiry_date ?? "");
  const [note, setNote] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [duplicateWarning, setDuplicateWarning] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const showNewVersionExpiry =
    mode === "new-version" &&
    Boolean(existingDocument) &&
    (EXPIRY_REQUIRED_DOC_TYPES.has(existingDocument!.doc_type) ||
      Boolean(existingDocument!.expiry_date));

  const requiresExpiry =
    mode === "create"
      ? EXPIRY_REQUIRED_DOC_TYPES.has(docType)
      : Boolean(
          existingDocument &&
            EXPIRY_REQUIRED_DOC_TYPES.has(existingDocument.doc_type),
        );

  const mutation = useMutation({
    mutationFn: async (ackDuplicate: boolean) => {
      if (!file) {
        throw new Error("Please choose a PDF or DOCX file.");
      }
      if (mode === "new-version" && existingDocument) {
        const uploaded = await uploadDocumentVersion(
          existingDocument.id,
          existingDocument.version,
          {
            file,
            note: note.trim() || undefined,
            acknowledge_duplicate: ackDuplicate,
          },
        );
        const prevExpiry = existingDocument.expiry_date ?? "";
        if (showNewVersionExpiry && expiryDate !== prevExpiry) {
          await updateDocument(
            existingDocument.id,
            existingDocument.version + 1,
            { expiry_date: expiryDate || null },
          );
        }
        return uploaded;
      }
      return createDocument({
        owner_type: ownerType,
        contract_id: contractId,
        supplier_id: supplierId,
        doc_type: docType,
        title: title.trim(),
        description: description.trim() || undefined,
        expiry_date: expiryDate || undefined,
        note: note.trim() || undefined,
        acknowledge_duplicate: ackDuplicate,
        file,
      });
    },
    onSuccess: () => {
      onSuccess();
    },
    onError: (err: unknown) => {
      if (err instanceof ApiError && err.code === "DUPLICATE_FILE") {
        setDuplicateWarning(
          "An identical file is already stored for this owner. You can cancel or upload it anyway.",
        );
        setErrorMsg(null);
      } else if (err instanceof ApiError) {
        setErrorMsg(err.message);
      } else if (err instanceof Error) {
        setErrorMsg(err.message);
      } else {
        setErrorMsg("Upload failed.");
      }
    },
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    setDuplicateWarning(null);
    if (!file) {
      setErrorMsg("Please choose a PDF or DOCX file.");
      return;
    }
    if (mode === "create" && !title.trim()) {
      setErrorMsg("Title is required.");
      return;
    }
    if (requiresExpiry && !expiryDate) {
      setErrorMsg("Expiry date is required for this certificate type.");
      return;
    }
    mutation.mutate(false);
  }

  function handleDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setDragActive(false);
    const dropped = e.dataTransfer.files?.[0];
    if (dropped) {
      setFile(dropped);
      setDuplicateWarning(null);
      setErrorMsg(null);
    }
  }

  const modalTitle =
    mode === "new-version" && existingDocument
      ? `Upload new version · ${existingDocument.title}`
      : ownerType === "CONTRACT"
        ? "Add contract attachment"
        : ownerType === "SUPPLIER"
          ? "Add supplier document"
          : "Add library document";

  return (
    <ModalShell title={modalTitle} onClose={onClose} widthClass="max-w-lg">
      <form onSubmit={handleSubmit} className="space-y-4">
        {mode === "create" && (
          <>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="doc-type-select"
                  className="mb-1 block text-xs font-semibold uppercase tracking-wide text-(--color-muted-foreground)"
                >
                  Document type <span className="text-(--color-danger-fg)">*</span>
                </label>
                <select
                  id="doc-type-select"
                  value={docType}
                  onChange={(e) => setDocType(e.target.value as DocumentType)}
                  className="w-full rounded-sm border border-(--color-input) bg-(--color-background) px-3 py-2 text-sm text-(--color-foreground) focus:border-(--color-accent) focus:outline-none"
                >
                  {allowedTypes.map((t) => (
                    <option key={t} value={t}>
                      {DOCUMENT_TYPE_LABELS[t]}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label
                  htmlFor="doc-expiry-input"
                  className="mb-1 block text-xs font-semibold uppercase tracking-wide text-(--color-muted-foreground)"
                >
                  Expiry date {requiresExpiry && <span className="text-(--color-danger-fg)">*</span>}
                </label>
                <input
                  id="doc-expiry-input"
                  type="date"
                  value={expiryDate}
                  onChange={(e) => setExpiryDate(e.target.value)}
                  required={requiresExpiry}
                  className="w-full rounded-sm border border-(--color-input) bg-(--color-background) px-3 py-2 text-sm text-(--color-foreground) focus:border-(--color-accent) focus:outline-none"
                />
              </div>
            </div>

            <div>
              <label
                htmlFor="doc-title-input"
                className="mb-1 block text-xs font-semibold uppercase tracking-wide text-(--color-muted-foreground)"
              >
                Title <span className="text-(--color-danger-fg)">*</span>
              </label>
              <input
                id="doc-title-input"
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                maxLength={200}
                required
                placeholder="e.g. ISO 27001 Certificate 2026"
                className="w-full rounded-sm border border-(--color-input) bg-(--color-background) px-3 py-2 text-sm text-(--color-foreground) focus:border-(--color-accent) focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="doc-desc-input"
                className="mb-1 block text-xs font-semibold uppercase tracking-wide text-(--color-muted-foreground)"
              >
                Description
              </label>
              <textarea
                id="doc-desc-input"
                rows={2}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                maxLength={500}
                className="w-full rounded-sm border border-(--color-input) bg-(--color-background) px-3 py-2 text-sm text-(--color-foreground) focus:border-(--color-accent) focus:outline-none"
              />
            </div>
          </>
        )}

        {showNewVersionExpiry && (
          <div>
            <label
              htmlFor="doc-new-version-expiry-input"
              className="mb-1 block text-xs font-semibold uppercase tracking-wide text-(--color-muted-foreground)"
            >
              New expiry date{" "}
              {requiresExpiry && <span className="text-(--color-danger-fg)">*</span>}
            </label>
            <input
              id="doc-new-version-expiry-input"
              type="date"
              value={expiryDate}
              onChange={(e) => setExpiryDate(e.target.value)}
              required={requiresExpiry}
              className="w-full rounded-sm border border-(--color-input) bg-(--color-background) px-3 py-2 text-sm text-(--color-foreground) focus:border-(--color-accent) focus:outline-none"
            />
          </div>
        )}

        <div>
          <label
            htmlFor="doc-note-input"
            className="mb-1 block text-xs font-semibold uppercase tracking-wide text-(--color-muted-foreground)"
          >
            Version note
          </label>
          <input
            id="doc-note-input"
            type="text"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            maxLength={500}
            placeholder="Optional note for this version"
            className="w-full rounded-sm border border-(--color-input) bg-(--color-background) px-3 py-2 text-sm text-(--color-foreground) focus:border-(--color-accent) focus:outline-none"
          />
        </div>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={handleDrop}
          className={`flex flex-col items-center justify-center rounded-sm border-2 border-dashed px-4 py-6 text-center transition-colors ${
            dragActive
              ? "border-(--color-accent) bg-(--color-surface-subtle)"
              : "border-(--color-border) bg-(--color-background)"
          }`}
        >
          <FileUp
            className="mb-2 h-6 w-6 text-(--color-muted-foreground)"
            aria-hidden="true"
          />
          <p className="text-sm text-(--color-foreground)">
            {file ? (
              <span className="font-semibold">{file.name}</span>
            ) : (
              "Drag and drop a PDF or DOCX here"
            )}
          </p>
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            className="sr-only"
            aria-label="Choose PDF or DOCX file"
            onChange={(e) => {
              const selected = e.target.files?.[0] ?? null;
              setFile(selected);
              setDuplicateWarning(null);
              setErrorMsg(null);
            }}
          />
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="mt-3 cursor-pointer rounded-sm border border-(--color-border) bg-(--color-card) px-3 py-1.5 text-xs font-semibold text-(--color-foreground) hover:bg-(--color-muted)"
          >
            Choose file
          </button>
        </div>

        {duplicateWarning && (
          <div
            role="alert"
            className="rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) p-3 text-sm text-(--color-warning-fg)"
          >
            <div className="flex items-start gap-2">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <div className="space-y-2">
                <p>{duplicateWarning}</p>
                <button
                  type="button"
                  disabled={mutation.isPending}
                  onClick={() => mutation.mutate(true)}
                  className="cursor-pointer rounded-sm bg-(--color-accent) px-3 py-1 text-xs font-semibold text-white hover:opacity-90 disabled:opacity-50"
                >
                  Upload anyway
                </button>
              </div>
            </div>
          </div>
        )}

        <FieldError id="upload-doc-error" message={errorMsg} />

        <div className="flex justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="cursor-pointer rounded-sm border border-(--color-border) bg-(--color-card) px-4 py-2 text-sm font-medium text-(--color-foreground) hover:bg-(--color-muted)"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={mutation.isPending}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-sm bg-(--color-accent) px-4 py-2 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-50"
          >
            <Upload className="h-4 w-4" aria-hidden="true" />
            {mutation.isPending ? "Uploading…" : "Upload"}
          </button>
        </div>
      </form>
    </ModalShell>
  );
}

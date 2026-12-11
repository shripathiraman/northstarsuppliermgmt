import { FileUp } from "lucide-react";
import type { FormEvent } from "react";
import type { ContractDetail } from "../../../api";
import { formatDate } from "../../../utils/format";
import { SearchableSelect } from "../../common/SearchableSelect";
import { VERSION_STATUS_OPTIONS } from "./types";

interface Step2VersionUploadProps {
  createdContract: ContractDetail;
  step2Error: string | null;
  selectedFile: File | null;
  isDraggingFile: boolean;
  setIsDraggingFile: (dragging: boolean) => void;
  handleFileSelect: (file: File | null) => void;
  versionStatus: "DRAFT" | "";
  setVersionStatus: (status: "DRAFT" | "") => void;
  versionStatusError: string | null;
  setVersionStatusError: (err: string | null) => void;
  versionNote: string;
  setVersionNote: (note: string) => void;
  step2Submitting: boolean;
  onSubmit: (e: FormEvent<HTMLFormElement>) => void;
  onSkip: () => void;
  /** Overrides for reuse outside the wizard (e.g. Upload new version). */
  submitLabel?: string;
  /** Shows a Back button that returns to the previous wizard step. */
  onBack?: () => void;
  skipLabel?: string;
}

export function Step2VersionUpload({
  createdContract,
  step2Error,
  selectedFile,
  isDraggingFile,
  setIsDraggingFile,
  handleFileSelect,
  versionStatus,
  setVersionStatus,
  versionStatusError,
  setVersionStatusError,
  versionNote,
  setVersionNote,
  step2Submitting,
  onSubmit,
  onSkip,
  onBack,
  submitLabel = "Upload & Continue to Approvers",
  skipLabel = "Skip for now",
}: Step2VersionUploadProps) {
  return (
    <form onSubmit={onSubmit} className="space-y-5 p-6">
      <div className="rounded-sm border border-(--color-info-border) bg-(--color-info-bg) px-4 py-3 text-xs text-(--color-foreground)">
        <strong>{createdContract.contract_ref}</strong> ·{" "}
        {createdContract.title} · Notice deadline{" "}
        <strong>{formatDate(createdContract.notice_deadline)}</strong>
      </div>

      {step2Error && (
        <div
          role="alert"
          className="rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-4 py-2.5 text-xs font-medium text-(--color-danger-fg)"
        >
          {step2Error}
        </div>
      )}

      <div>
        <label
          htmlFor="v-file"
          className="block text-xs font-semibold text-(--color-foreground)"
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
          className={`mt-2 flex flex-col items-center justify-center rounded-md border-2 border-dashed p-6 text-center transition-colors ${
            isDraggingFile
              ? "border-(--color-accent) bg-(--color-accent-subtle)"
              : "border-(--color-border) bg-(--color-surface-subtle)"
          }`}
        >
          <FileUp
            className={`mb-2 h-8 w-8 ${
              isDraggingFile
                ? "text-(--color-accent-text)"
                : "text-(--color-muted-foreground)"
            }`}
            aria-hidden="true"
          />
          <p className="mb-3 text-xs font-medium text-(--color-muted-foreground)">
            {isDraggingFile
              ? "Drop PDF or DOCX file here to attach"
              : "Drag and drop a PDF or DOCX file here, or choose a file"}
          </p>
          <input
            id="v-file"
            type="file"
            accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            onChange={(e) => handleFileSelect(e.target.files?.[0] ?? null)}
            className="text-xs text-(--color-muted-foreground) file:mr-3 file:cursor-pointer file:rounded-sm file:border-0 file:bg-(--color-primary) file:px-3.5 file:py-1.5 file:text-xs file:font-semibold file:text-(--color-on-primary) hover:file:opacity-90"
          />
          {selectedFile && (
            <div className="mt-2.5 flex items-center gap-2 text-xs font-medium text-(--color-success-fg)">
              <span>
                Selected: {selectedFile.name} (
                {(selectedFile.size / 1024).toFixed(1)} KB)
              </span>
              <button
                type="button"
                onClick={() => handleFileSelect(null)}
                className="cursor-pointer rounded-sm border border-(--color-border) bg-(--color-card) px-2 py-0.5 text-[11px] font-semibold text-(--color-muted-foreground) hover:bg-(--color-surface-subtle)"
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
            className="block text-xs font-semibold text-(--color-foreground)"
          >
            Version status
          </label>
          <SearchableSelect
            id="v-status"
            value={versionStatus}
            options={VERSION_STATUS_OPTIONS}
            onChange={(val) => setVersionStatus(val as "DRAFT" | "")}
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
              className="mt-1 text-xs font-medium text-(--color-destructive)"
            >
              {versionStatusError}
            </p>
          )}
        </div>

        <div>
          <label
            htmlFor="v-note"
            className="block text-xs font-semibold text-(--color-foreground)"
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
            className="mt-1 h-9.5 w-full rounded-sm border border-(--color-border) bg-(--color-card) px-3 text-sm text-(--color-foreground) placeholder:text-(--color-muted-foreground)"
          />
        </div>
      </div>

      <div className="flex justify-between gap-3 border-t border-(--color-border) pt-4">
        <div className="flex gap-3">
          {onBack && (
            <button
              type="button"
              onClick={onBack}
              className="h-9.5 cursor-pointer rounded-sm border border-(--color-border) bg-(--color-card) px-4 text-xs font-semibold text-(--color-foreground) hover:bg-(--color-surface-subtle)"
            >
              Back
            </button>
          )}
        <button
          type="button"
          onClick={onSkip}
          className="h-9.5 cursor-pointer rounded-sm border border-(--color-border) bg-(--color-card) px-4 text-xs font-semibold text-(--color-muted-foreground) hover:bg-(--color-surface-subtle) hover:text-(--color-foreground)"
        >
          {skipLabel}
        </button>
        </div>
        <button
          type="submit"
          disabled={step2Submitting}
          className="h-9.5 cursor-pointer rounded-sm bg-(--color-primary) px-5 text-xs font-semibold text-(--color-on-primary) transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {step2Submitting ? "Uploading..." : submitLabel}
        </button>
      </div>
    </form>
  );
}

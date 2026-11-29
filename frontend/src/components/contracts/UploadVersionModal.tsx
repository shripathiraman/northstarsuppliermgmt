import { AlertTriangle } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import {
  uploadContractVersion,
  withRequestConcurrency,
  type ContractDetail,
  type ContractVersion,
} from "../../api";
import { isStaleVersionError, useStableIdempotencyKey } from "../../utils/concurrency";
import { formatApiError } from "../../utils/format";
import { ModalShell } from "../common/ModalShell";
import { Step2VersionUpload } from "./CreateContractWizard/Step2VersionUpload";
import { validateUploadFile } from "./CreateContractWizard/types";

interface UploadVersionModalProps {
  contract: ContractDetail;
  onClose: () => void;
  onUploaded: (version: ContractVersion) => void;
}

export function UploadVersionModal({ contract, onClose, onUploaded }: UploadVersionModalProps) {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isDraggingFile, setIsDraggingFile] = useState(false);
  const [versionStatus, setVersionStatus] = useState<"DRAFT" | "">("DRAFT");
  const [versionStatusError, setVersionStatusError] = useState<string | null>(null);
  const [versionNote, setVersionNote] = useState("");
  const [isSignedCopy, setIsSignedCopy] = useState(contract.status === "APPROVED");
  const [error, setError] = useState<string | null>(null);
  const [confirmReset, setConfirmReset] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const submittingRef = useRef(false);
  const idempotency = useStableIdempotencyKey();

  const approvalsLocked = ["SIGNED", "ACTIVE", "TERMINATED"].includes(contract.status);
  const completedReviews = approvalsLocked
    ? 0
    : (contract.current_cycle?.steps ?? []).filter(
        (s) => s.status === "APPROVED" || s.status === "RETURNED",
      ).length;

  function handleFileSelect(file: File | null) {
    setConfirmReset(false);
    if (!file) {
      setSelectedFile(null);
      return;
    }
    const problem = validateUploadFile(file);
    if (problem) {
      setSelectedFile(null);
      setError(problem);
      return;
    }
    setError(null);
    setSelectedFile(file);
  }

  async function upload(file: File) {
    if (submittingRef.current) return;
    submittingRef.current = true;
    setSubmitting(true);
    setError(null);
    try {
      const note = versionNote.trim() || undefined;
      const key = idempotency.getKeyFor({
        id: contract.id,
        version: contract.version,
        name: file.name,
        size: file.size,
        isSignedCopy,
        note,
      });
      const created = await withRequestConcurrency(
        { idempotencyKey: key, ifMatch: contract.version ?? null },
        () =>
          uploadContractVersion(contract.id, {
            file,
            version_status: "DRAFT",
            is_signed: isSignedCopy || undefined,
            note,
          }),
      );
      idempotency.clearKey();
      onUploaded(created);
    } catch (err: unknown) {
      setError(
        isStaleVersionError(err)
          ? "This contract was changed by someone else. Close this dialog and reopen it to upload against the latest version."
          : formatApiError(err, "Failed to upload document version."),
      );
      setConfirmReset(false);
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  }

  function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!selectedFile) {
      setError("Please choose a PDF or DOCX file.");
      return;
    }
    if (completedReviews > 0 && !confirmReset) {
      setConfirmReset(true);
      return;
    }
    void upload(selectedFile);
  }

  return (
    <ModalShell title={`Upload new version · ${contract.contract_ref}`} onClose={onClose}>
      {confirmReset && (
        <div
          role="alert"
          className="mx-6 mt-5 flex items-start gap-2 rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) px-4 py-3 text-xs text-(--color-warning-fg)"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>
            Uploading a new draft resets {completedReviews} completed review
            {completedReviews === 1 ? "" : "s"} to Pending. Click “Confirm upload” to continue.
          </span>
        </div>
      )}
      {contract.status === "APPROVED" && (
        <div className="mx-6 mt-4 rounded-sm border border-(--color-info-border) bg-(--color-info-bg) px-4 py-2.5 text-xs text-(--color-foreground)">
          <label className="flex cursor-pointer items-center gap-2 font-medium">
            <input
              type="checkbox"
              checked={isSignedCopy}
              onChange={(e) => setIsSignedCopy(e.target.checked)}
              className="h-4 w-4 rounded-sm border-(--color-border)"
            />
            Mark as signed executed copy (activates contract immediately)
          </label>
        </div>
      )}
      <Step2VersionUpload
        createdContract={contract}
        step2Error={error}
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
        step2Submitting={submitting}
        onSubmit={handleSubmit}
        onSkip={onClose}
        skipLabel="Cancel"
        submitLabel={confirmReset ? "Confirm upload" : "Upload new version"}
      />
    </ModalShell>
  );
}

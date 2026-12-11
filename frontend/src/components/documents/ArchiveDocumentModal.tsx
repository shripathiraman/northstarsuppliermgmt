import { useMutation } from "@tanstack/react-query";
import { Archive } from "lucide-react";
import { useState, type FormEvent } from "react";
import { ApiError, archiveDocument, type DocumentListItem } from "../../api";
import { FieldError } from "../common/FieldError";
import { ModalShell } from "../common/ModalShell";

interface ArchiveDocumentModalProps {
  document: DocumentListItem;
  onClose: () => void;
  onSuccess: () => void;
}

export function ArchiveDocumentModal({
  document: doc,
  onClose,
  onSuccess,
}: ArchiveDocumentModalProps) {
  const [reason, setReason] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const mutation = useMutation({
    mutationFn: () => archiveDocument(doc.id, doc.version, reason.trim()),
    onSuccess: () => {
      onSuccess();
    },
    onError: (err: unknown) => {
      if (err instanceof ApiError) {
        setErrorMsg(err.message);
      } else {
        setErrorMsg("Failed to archive document.");
      }
    },
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (reason.trim().length < 3) {
      setErrorMsg("Please enter a reason (at least 3 characters).");
      return;
    }
    setErrorMsg(null);
    mutation.mutate();
  }

  return (
    <ModalShell
      title="Archive document"
      onClose={onClose}
      widthClass="max-w-md"
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <p className="text-xs text-(--color-muted-foreground)">
          Archive &ldquo;{doc.title}&rdquo;. Archived documents are hidden from default lists and search, while all versions and audit history are preserved.
        </p>
        <div>
          <label
            htmlFor="archive-doc-reason"
            className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-(--color-muted-foreground)"
          >
            Reason <span className="text-(--color-danger-fg)">*</span>
          </label>
          <textarea
            id="archive-doc-reason"
            rows={3}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            maxLength={300}
            required
            placeholder="e.g. Superseded by 2027 renewal policy"
            className="w-full rounded-sm border border-(--color-input) bg-(--color-background) px-3 py-2 text-sm text-(--color-foreground) focus:border-(--color-accent) focus:outline-none"
          />
          <FieldError id="archive-doc-reason-error" message={errorMsg} />
        </div>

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
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-sm bg-(--color-danger-fg) px-4 py-2 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-50"
          >
            <Archive className="h-4 w-4" aria-hidden="true" />
            {mutation.isPending ? "Archiving…" : "Archive document"}
          </button>
        </div>
      </form>
    </ModalShell>
  );
}

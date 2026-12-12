import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, FileText, History, Pencil, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import {
  DOCUMENT_TYPE_LABELS,
  EXPIRY_REQUIRED_DOC_TYPES,
  fetchDocumentDetail,
  updateDocument,
  type DocumentDetail,
  type ApiError,
} from "../../api";
import { formatDate, formatDateTime } from "../../utils/format";
import { ComplianceStatusChip } from "./ComplianceStatusChip";
import { ExtractionStatusBadge } from "./ExtractionStatusBadge";

interface DocumentDetailDrawerProps {
  documentId: string;
  canWrite?: boolean;
  onUpdated?: () => void;
  onClose: () => void;
  onViewVersion: (documentId: string, versionId: string, title: string) => void;
}

export function DocumentDetailDrawer({
  documentId,
  canWrite = false,
  onUpdated,
  onClose,
  onViewVersion,
}: DocumentDetailDrawerProps) {
  const closeBtnRef = useRef<HTMLButtonElement>(null);
  const queryClient = useQueryClient();
  const [editingExpiry, setEditingExpiry] = useState(false);
  const [draftExpiry, setDraftExpiry] = useState("");
  const [expiryError, setExpiryError] = useState<string | null>(null);

  useEffect(() => {
    closeBtnRef.current?.focus();
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  const { data: doc, isLoading, error } = useQuery<DocumentDetail, ApiError>({
    queryKey: ["documentDetail", documentId],
    queryFn: () => fetchDocumentDetail(documentId),
  });

  const expiryMutation = useMutation({
    mutationFn: (nextExpiry: string | null) => {
      if (!doc) throw new Error("Document not loaded");
      return updateDocument(doc.id, doc.version, { expiry_date: nextExpiry });
    },
    onSuccess: (updated) => {
      queryClient.setQueryData(["documentDetail", documentId], updated);
      setEditingExpiry(false);
      setExpiryError(null);
      onUpdated?.();
    },
    onError: (err: unknown) => {
      setExpiryError(
        err instanceof Error ? err.message : "Failed to update expiry date.",
      );
    },
  });

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/45"
      onPointerDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={doc ? `Document details: ${doc.title}` : "Document details"}
        className="flex h-full w-full max-w-xl flex-col border-l border-(--color-border) bg-(--color-card) shadow-xl"
      >
        <div className="flex items-center justify-between border-b border-(--color-border) px-5 py-4">
          <div className="min-w-0">
            <h2 className="truncate text-base font-semibold text-(--color-foreground)">
              {doc ? doc.title : "Document details"}
            </h2>
            {doc && (
              <p className="text-xs text-(--color-muted-foreground)">
                {DOCUMENT_TYPE_LABELS[doc.doc_type]} · {doc.owner_label}
              </p>
            )}
          </div>
          <button
            ref={closeBtnRef}
            type="button"
            onClick={onClose}
            aria-label="Close document details"
            className="cursor-pointer rounded-sm p-1.5 text-(--color-muted-foreground) hover:bg-(--color-muted) hover:text-(--color-foreground)"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <div className="flex-1 space-y-6 overflow-y-auto px-5 py-4">
          {isLoading ? (
            <div className="space-y-3">
              <div className="h-16 animate-pulse rounded-sm bg-(--color-muted)" />
              <div className="h-32 animate-pulse rounded-sm bg-(--color-muted)" />
            </div>
          ) : error || !doc ? (
            <p className="text-sm text-(--color-danger-fg)">
              {error?.message ?? "Unable to load document details."}
            </p>
          ) : (
            <>
              <section className="space-y-2 rounded-sm border border-(--color-border) bg-(--color-background) p-3 text-sm">
                {doc.description && (
                  <p className="text-(--color-foreground)">{doc.description}</p>
                )}
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div>
                    <span className="text-(--color-muted-foreground)">Status: </span>
                    <span className="font-semibold text-(--color-foreground)">
                      {doc.status}
                    </span>
                  </div>
                  <div>
                    <span className="text-(--color-muted-foreground)">Expiry: </span>
                    {editingExpiry ? (
                      <span className="mt-1 flex flex-wrap items-center gap-1.5">
                        <input
                          type="date"
                          aria-label="Edit expiry date"
                          value={draftExpiry}
                          onChange={(e) => setDraftExpiry(e.target.value)}
                          className="rounded-sm border border-(--color-input) bg-(--color-card) px-2 py-1 text-xs text-(--color-foreground)"
                        />
                        <button
                          type="button"
                          disabled={expiryMutation.isPending}
                          onClick={() => {
                            if (
                              EXPIRY_REQUIRED_DOC_TYPES.has(doc.doc_type) &&
                              !draftExpiry
                            ) {
                              setExpiryError(
                                "Expiry date is required for this certificate type.",
                              );
                              return;
                            }
                            expiryMutation.mutate(draftExpiry || null);
                          }}
                          className="cursor-pointer rounded-sm bg-(--color-accent) px-2 py-1 text-[11px] font-semibold text-white hover:opacity-90 disabled:opacity-50"
                        >
                          {expiryMutation.isPending ? "Saving…" : "Save"}
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setEditingExpiry(false);
                            setExpiryError(null);
                          }}
                          className="cursor-pointer rounded-sm border border-(--color-border) bg-(--color-card) px-2 py-1 text-[11px] font-medium text-(--color-foreground) hover:bg-(--color-muted)"
                        >
                          Cancel
                        </button>
                        {expiryError && (
                          <span className="w-full text-[11px] text-(--color-danger-fg)">
                            {expiryError}
                          </span>
                        )}
                      </span>
                    ) : (
                      <span className="inline-flex flex-wrap items-center gap-1.5">
                        {doc.expiry_date ? (
                          <>
                            <span>{formatDate(doc.expiry_date)}</span>
                            <ComplianceStatusChip expiryDate={doc.expiry_date} />
                          </>
                        ) : (
                          <span>—</span>
                        )}
                        {canWrite && doc.status === "ACTIVE" && (
                          <button
                            type="button"
                            onClick={() => {
                              setDraftExpiry(doc.expiry_date ?? "");
                              setExpiryError(null);
                              setEditingExpiry(true);
                            }}
                            aria-label="Edit expiry date"
                            className="inline-flex cursor-pointer items-center gap-1 rounded-sm border border-(--color-border) bg-(--color-card) px-1.5 py-0.5 text-[11px] font-medium text-(--color-foreground) hover:bg-(--color-muted)"
                          >
                            <Pencil className="h-3 w-3" aria-hidden="true" />
                            Edit
                          </button>
                        )}
                      </span>
                    )}
                  </div>
                </div>
                {doc.archived_reason && (
                  <p className="text-xs text-(--color-danger-fg)">
                    Archived reason: {doc.archived_reason}
                  </p>
                )}
              </section>

              <section className="space-y-2">
                <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-(--color-muted-foreground)">
                  <FileText className="h-3.5 w-3.5" aria-hidden="true" />
                  Version history ({doc.versions.length})
                </h3>
                <ul className="divide-y divide-(--color-border) rounded-sm border border-(--color-border)">
                  {doc.versions.map((ver) => {
                    const isCurrent = ver.version_no === doc.current_version_no;
                    return (
                      <li
                        key={ver.id}
                        className={`flex flex-wrap items-center justify-between gap-2 px-3 py-2.5 text-sm ${
                          isCurrent ? "" : "opacity-65"
                        }`}
                      >
                        <div className="min-w-0 space-y-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-semibold text-(--color-foreground)">
                              v{ver.version_no} · {ver.file_name}
                            </span>
                            {isCurrent ? (
                              <span className="rounded-sm border border-(--color-success-border) bg-(--color-success-bg) px-1.5 py-0.5 text-[11px] font-semibold text-(--color-success-fg)">
                                Current
                              </span>
                            ) : (
                              <span className="rounded-sm border border-(--color-border) bg-(--color-muted) px-1.5 py-0.5 text-[11px] font-semibold text-(--color-muted-foreground)">
                                Superseded{" "}
                                {ver.superseded_at ? formatDate(ver.superseded_at) : ""}
                              </span>
                            )}
                            <ExtractionStatusBadge
                              status={ver.extraction_status}
                              error={ver.extraction_error}
                            />
                          </div>
                          <p className="text-xs text-(--color-muted-foreground)">
                            Uploaded by {ver.uploaded_by.full_name} ·{" "}
                            {formatDateTime(ver.uploaded_at)}
                            {ver.note ? ` · ${ver.note}` : ""}
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() => onViewVersion(doc.id, ver.id, doc.title)}
                          className="inline-flex cursor-pointer items-center gap-1 rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 py-1 text-xs font-medium text-(--color-foreground) hover:bg-(--color-muted)"
                        >
                          <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                          View
                        </button>
                      </li>
                    );
                  })}
                </ul>
              </section>

              <section className="space-y-2">
                <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-(--color-muted-foreground)">
                  <History className="h-3.5 w-3.5" aria-hidden="true" />
                  Audit trail ({doc.audit_events.length})
                </h3>
                <ul className="divide-y divide-(--color-border) rounded-sm border border-(--color-border) text-xs">
                  {doc.audit_events.map((ev) => (
                    <li key={ev.id} className="px-3 py-2">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-(--color-foreground)">
                          {ev.action}
                        </span>
                        <span className="text-(--color-muted-foreground)">
                          {formatDateTime(ev.occurred_at)}
                        </span>
                      </div>
                      <p className="text-(--color-muted-foreground)">
                        By {ev.actor_name}
                      </p>
                    </li>
                  ))}
                </ul>
              </section>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

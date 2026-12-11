import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileText,
  X,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import {
  ApiError,
  fetchContractVersions,
  fetchDocumentDetail,
  fetchDocumentVersionFile,
  fetchVersionFile,
  type ContractVersion,
  type DocumentVersion,
} from "../../api";
import { renderDocxToSanitizedHtml } from "../../utils/docxPreview";
import { formatDateTime } from "../../utils/format";

interface DocumentViewerProps {
  contractId?: string;
  documentId?: string;
  contractTitle: string;
  contractRef: string;
  currentVersionId: string | null;
  initialVersionId: string;
  initialPage?: number | null;
  onClose: () => void;
}

const PDF_MIME = "application/pdf";

function triggerBrowserDownload(blob: Blob, fileName: string): void {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = fileName;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function versionBadge(ver: ContractVersion | DocumentVersion) {
  if ("version_status" in ver) {
    if (ver.version_status === "APPROVED") {
      return (
        <span className="inline-flex items-center gap-1 rounded-sm border border-(--color-success-border) bg-(--color-success-bg) px-2 py-0.5 text-[11px] font-semibold text-(--color-success-fg)">
          <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
          Approved
        </span>
      );
    }
    if (ver.version_status === "DRAFT") {
      return (
        <span className="inline-flex items-center rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) px-2 py-0.5 text-[11px] font-semibold text-(--color-warning-fg)">
          Draft
        </span>
      );
    }
    return (
      <span className="inline-flex items-center rounded-sm border border-(--color-border) bg-(--color-muted) px-2 py-0.5 text-[11px] font-semibold text-(--color-muted-foreground)">
        Superseded
      </span>
    );
  }
  if (!ver.superseded_at) {
    return (
      <span className="inline-flex items-center gap-1 rounded-sm border border-(--color-success-border) bg-(--color-success-bg) px-2 py-0.5 text-[11px] font-semibold text-(--color-success-fg)">
        <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
        Current
      </span>
    );
  }
  return (
    <span className="inline-flex items-center rounded-sm border border-(--color-border) bg-(--color-muted) px-2 py-0.5 text-[11px] font-semibold text-(--color-muted-foreground)">
      Superseded
    </span>
  );
}

export function DocumentViewer({
  contractId,
  documentId,
  contractTitle,
  contractRef,
  currentVersionId,
  initialVersionId,
  initialPage,
  onClose,
}: DocumentViewerProps) {
  const queryClient = useQueryClient();
  const [selectedVersionId, setSelectedVersionId] = useState(initialVersionId);
  const [fileState, setFileState] = useState<{
    loading: boolean;
    pdfUrl: string | null;
    docxHtml: string | null;
    docxFallbackMessage: string | null;
    downloadBlob: Blob | null;
    fileName: string | null;
    error: string | null;
  }>({
    loading: true,
    pdfUrl: null,
    docxHtml: null,
    docxFallbackMessage: null,
    downloadBlob: null,
    fileName: null,
    error: null,
  });

  const versionsQuery = useQuery<Array<ContractVersion | DocumentVersion>>({
    queryKey: documentId
      ? ["document-versions", documentId]
      : ["contract-versions", contractId],
    queryFn: async () => {
      if (documentId) {
        const detail = await fetchDocumentDetail(documentId);
        return detail.versions;
      }
      if (contractId) {
        return fetchContractVersions(contractId);
      }
      return [];
    },
  });

  const selectedVersion = versionsQuery.data?.find(
    (v) => v.id === selectedVersionId,
  );
  const selectedFileNameRef = useRef<string | undefined>(undefined);
  selectedFileNameRef.current = selectedVersion?.file_name;

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;

    setFileState({
      loading: true,
      pdfUrl: null,
      docxHtml: null,
      docxFallbackMessage: null,
      downloadBlob: null,
      fileName: null,
      error: null,
    });

    const fetchPromise = documentId
      ? fetchDocumentVersionFile(documentId, selectedVersionId)
      : fetchVersionFile(contractId ?? "", selectedVersionId);

    fetchPromise
      .then(async ({ blob, contentType, fileName }) => {
        if (!active) return;
        const resolvedName =
          fileName || selectedFileNameRef.current || "contract-document";

        if (contractId) {
          void queryClient.invalidateQueries({
            queryKey: ["contract-activity", contractId],
          });
        }

        if (contentType.includes(PDF_MIME)) {
          objectUrl = URL.createObjectURL(blob);
          const pageSuffix =
            initialPage && initialPage > 0 ? `#page=${initialPage}` : "";
          setFileState({
            loading: false,
            pdfUrl: `${objectUrl}${pageSuffix}`,
            docxHtml: null,
            docxFallbackMessage: null,
            downloadBlob: blob,
            fileName: resolvedName,
            error: null,
          });
          return;
        }

        try {
          const html = await renderDocxToSanitizedHtml(blob);
          if (!active) return;
          setFileState({
            loading: false,
            pdfUrl: null,
            docxHtml: html,
            docxFallbackMessage: null,
            downloadBlob: blob,
            fileName: resolvedName,
            error: null,
          });
        } catch {
          if (!active) return;
          setFileState({
            loading: false,
            pdfUrl: null,
            docxHtml: null,
            docxFallbackMessage:
              "Unable to render inline preview for this DOCX file. You can download it instead.",
            downloadBlob: blob,
            fileName: resolvedName,
            error: null,
          });
        }
      })
      .catch((err: unknown) => {
        if (!active) return;
        let msg = "Document unavailable – contact Procurement.";
        if (err instanceof ApiError && err.code !== "FILE_NOT_FOUND") {
          msg = err.message;
        }
        setFileState({
          loading: false,
          pdfUrl: null,
          docxHtml: null,
          docxFallbackMessage: null,
          downloadBlob: null,
          fileName: null,
          error: msg,
        });
      });

    return () => {
      active = false;
      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [contractId, documentId, initialPage, selectedVersionId, queryClient]);

  const isSupersededSelection =
    selectedVersion !== undefined &&
    (("version_status" in selectedVersion &&
      selectedVersion.version_status === "SUPERSEDED") ||
      (currentVersionId !== null && selectedVersion.id !== currentVersionId));

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`Document viewer for ${contractTitle}`}
      className="fixed inset-0 z-50 flex flex-col bg-(--color-overlay) p-4 backdrop-blur-xs"
    >
      <div className="mx-auto flex h-full w-full max-w-7xl flex-col overflow-hidden rounded-md border border-(--color-border) bg-(--color-card) shadow-xl">
        {/* Viewer Top Bar */}
        <div className="flex items-center gap-3 border-b border-(--color-border) bg-(--color-card) px-5 py-3 text-(--color-foreground)">
          <FileText
            className="h-5 w-5 text-(--color-accent-text)"
            aria-hidden="true"
          />
          <div className="min-w-0 flex-1">
            <h2 className="truncate text-sm font-semibold">{contractTitle}</h2>
            <p className="text-xs text-(--color-muted-foreground)">
              {contractRef}
            </p>
          </div>
          {fileState.downloadBlob && fileState.fileName && (
            <button
              type="button"
              onClick={() => {
                if (fileState.downloadBlob && fileState.fileName) {
                  triggerBrowserDownload(
                    fileState.downloadBlob,
                    fileState.fileName,
                  );
                }
              }}
              aria-label={`Download ${fileState.fileName}`}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-3 py-1.5 text-xs font-semibold text-(--color-foreground) hover:bg-(--color-muted) focus-visible:outline-2 focus-visible:outline-(--color-ring)"
            >
              <Download className="h-4 w-4" aria-hidden="true" />
              Download
            </button>
          )}
          <button
            type="button"
            onClick={onClose}
            aria-label="Close document viewer"
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-3 py-1.5 text-xs font-semibold text-(--color-foreground) hover:bg-(--color-muted) focus-visible:outline-2 focus-visible:outline-(--color-ring)"
          >
            <X className="h-4 w-4" aria-hidden="true" />
            Close
          </button>
        </div>

        {/* Status / Warning Banner */}
        {isSupersededSelection ? (
          <div
            role="status"
            className="flex items-center gap-2 border-b border-(--color-warning-border) bg-(--color-warning-bg) px-5 py-2.5 text-xs font-semibold text-(--color-warning-fg)"
          >
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>Superseded – not the current version</span>
          </div>
        ) : selectedVersion &&
          "version_status" in selectedVersion &&
          selectedVersion.version_status === "DRAFT" ? (
          <div
            role="status"
            className="flex items-center gap-2 border-b border-(--color-warning-border) bg-(--color-warning-bg) px-5 py-2.5 text-xs font-semibold text-(--color-warning-fg)"
          >
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>
              v{selectedVersion.version_no} · Draft – not approved
            </span>
          </div>
        ) : selectedVersion ? (
          <div className="flex items-center gap-2 border-b border-(--color-success-border) bg-(--color-success-bg) px-5 py-2 text-xs font-semibold text-(--color-success-fg)">
            <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>v{selectedVersion.version_no} · Approved version</span>
          </div>
        ) : null}

        {/* Content + Version History */}
        <div className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-[1fr_320px]">
          <div className="flex min-h-0 flex-col bg-(--color-surface-subtle)">
            {fileState.loading ? (
              <div className="flex flex-1 items-center justify-center text-sm text-(--color-muted-foreground)">
                Loading document...
              </div>
            ) : fileState.error ? (
              <div className="flex flex-1 items-center justify-center p-6">
                <div className="max-w-md rounded-md border border-(--color-border) bg-(--color-card) p-6 text-center shadow-lg">
                  <AlertTriangle
                    className="mx-auto mb-2 h-8 w-8 text-(--color-destructive)"
                    aria-hidden="true"
                  />
                  <p className="text-sm font-semibold text-(--color-foreground)">
                    {fileState.error}
                  </p>
                </div>
              </div>
            ) : fileState.pdfUrl ? (
              <iframe
                src={fileState.pdfUrl}
                title={fileState.fileName || "Contract PDF"}
                className="h-full w-full flex-1 border-0 bg-(--color-card)"
              />
            ) : fileState.docxHtml !== null ? (
              <div
                aria-label={fileState.fileName || "Contract DOCX preview"}
                className="flex-1 overflow-y-auto p-6"
              >
                <div className="mx-auto min-h-full w-full max-w-3xl rounded-sm border border-(--color-border) bg-(--color-card) px-8 py-8 sm:px-12 sm:py-10">
                  {fileState.docxHtml.trim().length > 0 ? (
                    <div
                      data-testid="docx-preview"
                      className="docx-preview-content"
                      dangerouslySetInnerHTML={{ __html: fileState.docxHtml }}
                    />
                  ) : (
                    <p className="text-sm text-(--color-muted-foreground)">
                      This DOCX document has no displayable text.
                    </p>
                  )}
                </div>
              </div>
            ) : (
              <div className="flex flex-1 items-center justify-center p-6">
                <div className="max-w-md rounded-md border border-(--color-border) bg-(--color-card) p-6 text-center shadow-lg">
                  <FileText
                    className="mx-auto mb-3 h-10 w-10 text-(--color-accent-text)"
                    aria-hidden="true"
                  />
                  <h3 className="text-base font-semibold text-(--color-foreground)">
                    {fileState.fileName}
                  </h3>
                  <p className="mt-1 text-xs text-(--color-muted-foreground)">
                    {fileState.docxFallbackMessage ??
                      "Preview unavailable. You can download the document."}
                  </p>
                  {fileState.downloadBlob && fileState.fileName && (
                    <button
                      type="button"
                      onClick={() => {
                        if (fileState.downloadBlob && fileState.fileName) {
                          triggerBrowserDownload(
                            fileState.downloadBlob,
                            fileState.fileName,
                          );
                        }
                      }}
                      className="mt-4 inline-flex cursor-pointer items-center gap-2 rounded-sm bg-(--color-primary) px-4 py-2 text-xs font-semibold text-(--color-on-primary) hover:opacity-90 focus-visible:outline-2 focus-visible:outline-(--color-ring)"
                    >
                      <Download className="h-4 w-4" aria-hidden="true" />
                      Download file
                    </button>
                  )}
                </div>
              </div>
            )}
          </div>

          <aside
            aria-label="Version history"
            className="flex min-h-0 flex-col border-t border-(--color-border) bg-(--color-card) lg:border-l lg:border-t-0"
          >
            <div className="border-b border-(--color-border) px-4 py-3 text-[11px] font-bold tracking-widest text-(--color-muted-foreground) uppercase">
              Version history
            </div>
            <div className="flex-1 overflow-y-auto">
              {versionsQuery.isLoading ? (
                <div className="p-4 text-xs text-(--color-muted-foreground)">
                  Loading versions...
                </div>
              ) : (
                <ul className="divide-y divide-(--color-border)">
                  {(versionsQuery.data ?? []).map((ver) => {
                    const isSelected = ver.id === selectedVersionId;
                    return (
                      <li key={ver.id}>
                        <button
                          type="button"
                          onClick={() => setSelectedVersionId(ver.id)}
                          aria-current={isSelected ? "true" : undefined}
                          className={`flex w-full cursor-pointer items-start gap-2.5 px-4 py-3 text-left text-xs transition focus-visible:outline-2 focus-visible:outline-inset focus-visible:outline-(--color-ring) ${
                            isSelected
                              ? "border-l-[3px] border-l-(--color-accent) bg-(--color-accent-subtle) pl-[13px]"
                              : "hover:bg-(--color-surface-subtle)"
                          }`}
                        >
                          <span className="w-7 shrink-0 font-bold text-(--color-foreground)">
                            v{ver.version_no}
                          </span>
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center justify-between gap-2">
                              <span className="truncate font-semibold text-(--color-foreground)">
                                {ver.file_name}
                              </span>
                              {versionBadge(ver)}
                            </div>
                            {ver.note && (
                              <p className="mt-1 text-[11px] text-(--color-muted-foreground)">
                                {ver.note}
                              </p>
                            )}
                            <p className="mt-1 text-[11px] text-(--color-muted-foreground)">
                              {ver.uploaded_by.full_name} ·{" "}
                              {formatDateTime(ver.uploaded_at)}
                            </p>
                          </div>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          </aside>
        </div>
      </div>
    </div>
  );
}

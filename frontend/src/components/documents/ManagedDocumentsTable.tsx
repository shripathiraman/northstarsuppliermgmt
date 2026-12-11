import { Archive, Eye, FileText, Info, Plus, Upload } from "lucide-react";
import { useState } from "react";
import {
  DOCUMENT_TYPE_LABELS,
  type DocumentListItem,
  type DocumentOwnerType,
} from "../../api";
import { formatDate, formatDateTime } from "../../utils/format";
import { DocumentViewer } from "../contracts/DocumentViewer";
import { ArchiveDocumentModal } from "./ArchiveDocumentModal";
import { ComplianceStatusChip } from "./ComplianceStatusChip";
import { DocumentDetailDrawer } from "./DocumentDetailDrawer";
import { ExtractionStatusBadge } from "./ExtractionStatusBadge";
import { UploadDocumentModal } from "./UploadDocumentModal";

interface ManagedDocumentsTableProps {
  title?: string;
  ownerType: DocumentOwnerType;
  contractId?: string;
  supplierId?: string;
  documents: DocumentListItem[];
  isLoading: boolean;
  canWrite: boolean;
  canArchive: boolean;
  showExpiry?: boolean;
  showOwnerColumn?: boolean;
  scrollMode?: "fill" | "bounded";
  addLabel?: string;
  emptyMessage?: string;
  onRefresh: () => void;
}

export function ManagedDocumentsTable({
  title,
  ownerType,
  contractId,
  supplierId,
  documents,
  isLoading,
  canWrite,
  canArchive,
  showExpiry = false,
  showOwnerColumn = false,
  scrollMode,
  addLabel = "Add document",
  emptyMessage = "No documents uploaded yet.",
  onRefresh,
}: ManagedDocumentsTableProps) {
  const [addOpen, setAddOpen] = useState(false);
  const [newVersionDoc, setNewVersionDoc] = useState<DocumentListItem | null>(null);
  const [archiveDoc, setArchiveDoc] = useState<DocumentListItem | null>(null);
  const [drawerDocId, setDrawerDocId] = useState<string | null>(null);
  const [viewerTarget, setViewerTarget] = useState<{
    documentId: string;
    versionId: string;
    title: string;
    ref: string;
  } | null>(null);

  return (
    <div
      className={
        scrollMode === "fill"
          ? "flex min-h-0 flex-1 flex-col"
          : "space-y-3"
      }
    >
      {(title || canWrite) && (
        <div className="flex shrink-0 flex-wrap items-center justify-between gap-2">
          {title ? (
            <h3 className="text-sm font-semibold text-(--color-foreground)">
              {title}
            </h3>
          ) : (
            <div />
          )}
          {canWrite && (
            <button
              type="button"
              onClick={() => setAddOpen(true)}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-sm bg-(--color-accent) px-3 py-1.5 text-xs font-semibold text-white hover:opacity-90"
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              {addLabel}
            </button>
          )}
        </div>
      )}

      {isLoading ? (
        <div className="space-y-2">
          <div className="h-12 animate-pulse rounded-sm bg-(--color-muted)" />
          <div className="h-12 animate-pulse rounded-sm bg-(--color-muted)" />
        </div>
      ) : documents.length === 0 ? (
        <p className="rounded-sm border border-(--color-border) bg-(--color-background) px-4 py-6 text-center text-sm text-(--color-muted-foreground)">
          {emptyMessage}
        </p>
      ) : (
        <div
          className={`overflow-x-auto rounded-sm border border-(--color-border) ${
            scrollMode === "fill"
              ? "min-h-0 flex-1 overflow-y-auto"
              : scrollMode === "bounded"
                ? "max-h-[60vh] overflow-y-auto"
                : ""
          }`}
        >
          <table className="w-full border-collapse text-left text-sm">
            <thead
              className={
                scrollMode ? "sticky top-0 z-10" : undefined
              }
            >
              <tr className="border-b border-(--color-border) bg-(--color-surface-subtle) text-xs font-semibold uppercase tracking-wide text-(--color-muted-foreground)">
                <th className="px-3 py-2.5">Type</th>
                <th className="px-3 py-2.5">Title</th>
                {showOwnerColumn && <th className="px-3 py-2.5">Owner</th>}
                {showExpiry && <th className="px-3 py-2.5">Expiry</th>}
                <th className="px-3 py-2.5">Current version</th>
                <th className="px-3 py-2.5">Text</th>
                <th className="px-3 py-2.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-(--color-border)">
              {documents.map((doc) => {
                const cur = doc.current_version;
                return (
                  <tr
                    key={doc.id}
                    className={doc.status === "ARCHIVED" ? "opacity-65" : ""}
                  >
                    <td className="px-3 py-2.5 text-xs font-medium text-(--color-muted-foreground)">
                      {DOCUMENT_TYPE_LABELS[doc.doc_type]}
                    </td>
                    <td className="px-3 py-2.5">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <FileText
                          className="h-3.5 w-3.5 shrink-0 text-(--color-accent-text)"
                          aria-hidden="true"
                        />
                        <span className="font-semibold text-(--color-foreground)">
                          {doc.title}
                        </span>
                        {doc.status === "ARCHIVED" && (
                          <span className="rounded-sm border border-(--color-border) bg-(--color-muted) px-1.5 py-0.5 text-[11px] font-semibold text-(--color-muted-foreground)">
                            Archived
                          </span>
                        )}
                      </div>
                      {doc.description && (
                        <p className="mt-0.5 text-xs text-(--color-muted-foreground)">
                          {doc.description}
                        </p>
                      )}
                    </td>
                    {showOwnerColumn && (
                      <td className="px-3 py-2.5 text-xs text-(--color-foreground)">
                        {doc.owner_label}
                      </td>
                    )}
                    {showExpiry && (
                      <td className="px-3 py-2.5">
                        <div className="flex flex-wrap items-center gap-1.5 text-xs">
                          {doc.expiry_date && (
                            <span className="text-(--color-foreground)">
                              {formatDate(doc.expiry_date)}
                            </span>
                          )}
                          <ComplianceStatusChip expiryDate={doc.expiry_date} />
                        </div>
                      </td>
                    )}
                    <td className="px-3 py-2.5 text-xs text-(--color-muted-foreground)">
                      {cur ? (
                        <div>
                          <span className="font-semibold text-(--color-foreground)">
                            v{cur.version_no}
                          </span>{" "}
                          · {cur.uploaded_by.full_name}
                          <div className="text-[11px]">
                            {formatDateTime(cur.uploaded_at)}
                          </div>
                        </div>
                      ) : (
                        `v${doc.current_version_no}`
                      )}
                    </td>
                    <td className="px-3 py-2.5">
                      <ExtractionStatusBadge
                        status={cur?.extraction_status}
                        error={cur?.extraction_error}
                        compact
                      />
                    </td>
                    <td className="px-3 py-2.5 text-right">
                      <div className="inline-flex flex-wrap items-center justify-end gap-1.5">
                        {cur && (
                          <button
                            type="button"
                            onClick={() =>
                              setViewerTarget({
                                documentId: doc.id,
                                versionId: cur.id,
                                title: doc.title,
                                ref: doc.owner_label,
                              })
                            }
                            className="inline-flex cursor-pointer items-center gap-1 rounded-sm border border-(--color-border) bg-(--color-card) px-2 py-1 text-xs font-medium text-(--color-foreground) hover:bg-(--color-muted)"
                          >
                            <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                            View
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => setDrawerDocId(doc.id)}
                          aria-label={`Details for ${doc.title}`}
                          className="inline-flex cursor-pointer items-center gap-1 rounded-sm border border-(--color-border) bg-(--color-card) px-2 py-1 text-xs font-medium text-(--color-foreground) hover:bg-(--color-muted)"
                        >
                          <Info className="h-3.5 w-3.5" aria-hidden="true" />
                          Details
                        </button>
                        {canWrite && doc.status === "ACTIVE" && (
                          <button
                            type="button"
                            onClick={() => setNewVersionDoc(doc)}
                            className="inline-flex cursor-pointer items-center gap-1 rounded-sm border border-(--color-border) bg-(--color-card) px-2 py-1 text-xs font-medium text-(--color-foreground) hover:bg-(--color-muted)"
                          >
                            <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                            New version
                          </button>
                        )}
                        {canArchive && doc.status === "ACTIVE" && (
                          <button
                            type="button"
                            onClick={() => setArchiveDoc(doc)}
                            className="inline-flex cursor-pointer items-center gap-1 rounded-sm border border-(--color-border) bg-(--color-card) px-2 py-1 text-xs font-medium text-(--color-danger-fg) hover:bg-(--color-muted)"
                          >
                            <Archive className="h-3.5 w-3.5" aria-hidden="true" />
                            Archive
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {addOpen && (
        <UploadDocumentModal
          mode="create"
          ownerType={ownerType}
          contractId={contractId}
          supplierId={supplierId}
          onClose={() => setAddOpen(false)}
          onSuccess={() => {
            setAddOpen(false);
            onRefresh();
          }}
        />
      )}

      {newVersionDoc && (
        <UploadDocumentModal
          mode="new-version"
          ownerType={newVersionDoc.owner_type}
          existingDocument={newVersionDoc}
          onClose={() => setNewVersionDoc(null)}
          onSuccess={() => {
            setNewVersionDoc(null);
            onRefresh();
          }}
        />
      )}

      {archiveDoc && (
        <ArchiveDocumentModal
          document={archiveDoc}
          onClose={() => setArchiveDoc(null)}
          onSuccess={() => {
            setArchiveDoc(null);
            onRefresh();
          }}
        />
      )}

      {drawerDocId && (
        <DocumentDetailDrawer
          documentId={drawerDocId}
          canWrite={canWrite}
          onUpdated={onRefresh}
          onClose={() => setDrawerDocId(null)}
          onViewVersion={(docId, verId, docTitle) => {
            setDrawerDocId(null);
            setViewerTarget({
              documentId: docId,
              versionId: verId,
              title: docTitle,
              ref: DOCUMENT_TYPE_LABELS[
                documents.find((d) => d.id === docId)?.doc_type ?? "OTHER_CONTRACT"
              ],
            });
          }}
        />
      )}

      {viewerTarget && (
        <DocumentViewer
          documentId={viewerTarget.documentId}
          contractTitle={viewerTarget.title}
          contractRef={viewerTarget.ref}
          currentVersionId={viewerTarget.versionId}
          initialVersionId={viewerTarget.versionId}
          onClose={() => setViewerTarget(null)}
        />
      )}
    </div>
  );
}

import { keepPreviousData, useQueries, useQuery } from "@tanstack/react-query";
import {
  BookOpen,
  Eye,
  FileSearch,
  Files,
  FolderOpen,
  Plus,
  Search,
} from "lucide-react";
import { useEffect, useState } from "react";
import {
  ApiError,
  DOCUMENT_TYPE_LABELS,
  LIBRARY_DOC_TYPES,
  fetchDocuments,
  searchInsideDocuments,
  type DocumentListItem,
  type DocumentOwnerType,
  type DocumentSearchHit,
  type DocumentType,
  type PaginatedResponse,
  type UserSummary,
} from "../api";
import { PaginationBar } from "../components/common/PaginationBar";
import { DocumentViewer } from "../components/contracts/DocumentViewer";
import { ManagedDocumentsTable } from "../components/documents/ManagedDocumentsTable";
import { UploadDocumentModal } from "../components/documents/UploadDocumentModal";

interface DocumentsPageProps {
  currentUser: UserSummary;
}

type DocumentsTab = "all" | "library";
type SearchMode = "titles" | "inside";
type LibraryDocumentType = (typeof LIBRARY_DOC_TYPES)[number];

function parseInitialParams() {
  const sp = new URLSearchParams(window.location.search);
  const tabParam = sp.get("tab");
  const ownerParam = sp.get("owner_type") as DocumentOwnerType | null;
  const expiringParam = sp.get("expiring_within_days");
  const qParam = sp.get("q") ?? "";
  return {
    tab: (tabParam === "library" ? "library" : "all") as DocumentsTab,
    ownerType:
      ownerParam === "CONTRACT" ||
      ownerParam === "SUPPLIER" ||
      ownerParam === "LIBRARY"
        ? ownerParam
        : ("" as const),
    expiringWithinDays: expiringParam ? Number(expiringParam) : undefined,
    q: qParam,
  };
}

const VERSION_STATUS_CHIP: Record<string, { label: string; cls: string }> = {
  SIGNED: {
    label: "Signed",
    cls: "border-(--color-success-border) bg-(--color-success-bg) text-(--color-success-fg)",
  },
  APPROVED: {
    label: "Approved",
    cls: "border-(--color-info-border) bg-(--color-info-bg) text-(--color-info-fg)",
  },
  DRAFT: {
    label: "Draft",
    cls: "border-(--color-warning-border) bg-(--color-warning-bg) text-(--color-warning-fg)",
  },
  SUPERSEDED: {
    label: "Superseded",
    cls: "border-(--color-border) bg-(--color-muted) text-(--color-muted-foreground)",
  },
};

export function DocumentsPage({ currentUser }: DocumentsPageProps) {
  const initial = parseInitialParams();
  const [activeTab, setActiveTab] = useState<DocumentsTab>(initial.tab);
  const [searchMode, setSearchMode] = useState<SearchMode>("titles");
  const [q, setQ] = useState(initial.q);
  const [ownerType, setOwnerType] = useState<DocumentOwnerType | "">(
    initial.ownerType,
  );
  const [docType, setDocType] = useState<DocumentType | "">("");
  const [expiringWithinDays, setExpiringWithinDays] = useState<
    number | undefined
  >(initial.expiringWithinDays);
  const [includeArchived, setIncludeArchived] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);
  const [libraryPages, setLibraryPages] = useState<
    Record<LibraryDocumentType, number>
  >(
    () =>
      Object.fromEntries(
        LIBRARY_DOC_TYPES.map((type) => [type, 1]),
      ) as Record<LibraryDocumentType, number>,
  );
  const [libraryPageSize, setLibraryPageSize] = useState(25);
  const [addLibraryOpen, setAddLibraryOpen] = useState(false);
  const [searchViewer, setSearchViewer] = useState<DocumentSearchHit | null>(
    null,
  );

  const isProcurementOrAdmin =
    currentUser.role === "PROCUREMENT" || currentUser.role === "ADMIN";

  // Sync URL query params for deep links
  useEffect(() => {
    const sp = new URLSearchParams();
    if (activeTab === "library") sp.set("tab", "library");
    if (ownerType) sp.set("owner_type", ownerType);
    if (expiringWithinDays !== undefined) {
      sp.set("expiring_within_days", String(expiringWithinDays));
    }
    if (q.trim()) sp.set("q", q.trim());
    const qs = sp.toString();
    const target = `/documents${qs ? `?${qs}` : ""}`;
    if (window.location.pathname + window.location.search !== target) {
      window.history.replaceState(null, "", target);
    }
  }, [activeTab, ownerType, expiringWithinDays, q]);

  const allDocsQuery = useQuery<PaginatedResponse<DocumentListItem>, ApiError>({
    queryKey: [
      "documents",
      "all",
      ownerType,
      docType,
      expiringWithinDays,
      includeArchived,
      searchMode === "titles" ? q.trim() : "",
      page,
      pageSize,
    ],
    queryFn: () =>
      fetchDocuments({
        owner_type: ownerType || undefined,
        doc_type: docType ? [docType] : undefined,
        expiring_within_days: expiringWithinDays,
        include_archived: isProcurementOrAdmin ? includeArchived : false,
        q: searchMode === "titles" && q.trim() ? q.trim() : undefined,
        page,
        size: pageSize,
      }),
    placeholderData: keepPreviousData,
    enabled: activeTab === "all" && searchMode === "titles",
  });

  const insideSearchQuery = useQuery<DocumentSearchHit[], ApiError>({
    queryKey: ["documents", "inside-search", q.trim()],
    queryFn: () => searchInsideDocuments(q.trim(), 25),
    enabled: searchMode === "inside" && q.trim().length >= 3,
  });

  const libraryQueries = useQueries({
    queries: LIBRARY_DOC_TYPES.map((type) => ({
      queryKey: [
        "documents",
        "library",
        type,
        includeArchived,
        libraryPages[type],
        libraryPageSize,
      ],
      queryFn: () =>
        fetchDocuments({
          owner_type: "LIBRARY",
          doc_type: [type],
          include_archived: isProcurementOrAdmin ? includeArchived : false,
          page: libraryPages[type],
          size: libraryPageSize,
        }),
      placeholderData: keepPreviousData,
      enabled: activeTab === "library",
    })),
  });

  function resetLibraryPages() {
    setLibraryPages(
      Object.fromEntries(LIBRARY_DOC_TYPES.map((type) => [type, 1])) as Record<
        LibraryDocumentType,
        number
      >,
    );
  }

  return (
    <div className="mx-auto flex min-h-0 w-full max-w-6xl flex-1 flex-col gap-5 pb-8">
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-bold text-(--color-foreground)">
            <FolderOpen className="h-5 w-5 text-(--color-primary)" aria-hidden="true" />
            Documents
          </h1>
          <p className="mt-0.5 text-sm text-(--color-muted-foreground)">
            Contract attachments, supplier compliance certificates, and controlled templates.
          </p>
        </div>

        {activeTab === "library" && isProcurementOrAdmin && (
          <button
            type="button"
            onClick={() => setAddLibraryOpen(true)}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-sm bg-(--color-accent) px-3.5 py-2 text-xs font-semibold text-white hover:opacity-90"
          >
            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
            Add library document
          </button>
        )}
      </div>

      {/* Tabs */}
      <div
        role="tablist"
        aria-label="Document views"
        className="flex shrink-0 gap-1 border-b border-(--color-border)"
      >
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "all"}
          onClick={() => setActiveTab("all")}
          className={`inline-flex cursor-pointer items-center gap-1.5 border-b-2 px-4 py-2 text-sm font-semibold transition-colors ${
            activeTab === "all"
              ? "border-(--color-accent) text-(--color-foreground)"
              : "border-transparent text-(--color-muted-foreground) hover:text-(--color-foreground)"
          }`}
        >
          <Files className="h-4 w-4" aria-hidden="true" />
          All documents
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "library"}
          onClick={() => {
            setActiveTab("library");
            setSearchMode("titles");
          }}
          className={`inline-flex cursor-pointer items-center gap-1.5 border-b-2 px-4 py-2 text-sm font-semibold transition-colors ${
            activeTab === "library"
              ? "border-(--color-accent) text-(--color-foreground)"
              : "border-transparent text-(--color-muted-foreground) hover:text-(--color-foreground)"
          }`}
        >
          <BookOpen className="h-4 w-4" aria-hidden="true" />
          Library
        </button>
      </div>

      {/* Search & Filters */}
      {activeTab === "all" && (
        <section className="shrink-0 space-y-3 rounded-md border border-(--color-border) bg-(--color-card) p-4">
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative min-w-[220px] flex-1">
              <Search
                className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-(--color-muted-foreground)"
                aria-hidden="true"
              />
              <input
                type="search"
                value={q}
                onChange={(e) => {
                  setQ(e.target.value);
                  setPage(1);
                }}
                aria-label="Search documents"
                placeholder={
                  searchMode === "inside"
                    ? "Search inside extracted text (min 3 chars)…"
                    : "Search titles, descriptions, or file names…"
                }
                className="w-full rounded-sm border border-(--color-input) bg-(--color-background) py-2 pr-3 pl-9 text-sm text-(--color-foreground) focus:border-(--color-accent) focus:outline-none"
              />
            </div>

            <div
              role="group"
              aria-label="Search mode"
              className="inline-flex rounded-sm border border-(--color-border) bg-(--color-background) p-0.5 text-xs"
            >
              <button
                type="button"
                onClick={() => setSearchMode("titles")}
                className={`cursor-pointer rounded-sm px-3 py-1.5 font-semibold ${
                  searchMode === "titles"
                    ? "bg-(--color-accent) text-white"
                    : "text-(--color-muted-foreground) hover:text-(--color-foreground)"
                }`}
              >
                Titles
              </button>
              <button
                type="button"
                onClick={() => setSearchMode("inside")}
                className={`inline-flex cursor-pointer items-center gap-1 rounded-sm px-3 py-1.5 font-semibold ${
                  searchMode === "inside"
                    ? "bg-(--color-accent) text-white"
                    : "text-(--color-muted-foreground) hover:text-(--color-foreground)"
                }`}
              >
                <FileSearch className="h-3.5 w-3.5" aria-hidden="true" />
                Inside documents
              </button>
            </div>
          </div>

          {searchMode === "titles" && (
            <div className="flex flex-wrap items-center gap-3 text-xs">
              <select
                aria-label="Filter by owner"
                value={ownerType}
                onChange={(e) => {
                  setOwnerType(e.target.value as DocumentOwnerType | "");
                  setPage(1);
                }}
                className="rounded-sm border border-(--color-input) bg-(--color-background) px-2.5 py-1.5 text-xs text-(--color-foreground)"
              >
                <option value="">All owners</option>
                <option value="CONTRACT">Contract attachments</option>
                <option value="SUPPLIER">Supplier documents</option>
                <option value="LIBRARY">Library</option>
              </select>

              <select
                aria-label="Filter by document type"
                value={docType}
                onChange={(e) => {
                  setDocType(e.target.value as DocumentType | "");
                  setPage(1);
                }}
                className="rounded-sm border border-(--color-input) bg-(--color-background) px-2.5 py-1.5 text-xs text-(--color-foreground)"
              >
                <option value="">All types</option>
                {(Object.keys(DOCUMENT_TYPE_LABELS) as DocumentType[]).map(
                  (dt) => (
                    <option key={dt} value={dt}>
                      {DOCUMENT_TYPE_LABELS[dt]}
                    </option>
                  ),
                )}
              </select>

              <select
                aria-label="Filter by expiry"
                value={expiringWithinDays ?? ""}
                onChange={(e) => {
                  setExpiringWithinDays(
                    e.target.value ? Number(e.target.value) : undefined,
                  );
                  setPage(1);
                }}
                className="rounded-sm border border-(--color-input) bg-(--color-background) px-2.5 py-1.5 text-xs text-(--color-foreground)"
              >
                <option value="">Any expiry</option>
                <option value="30">Expiring within 30 days</option>
                <option value="60">Expiring within 60 days</option>
              </select>

              {isProcurementOrAdmin && (
                <label className="inline-flex cursor-pointer items-center gap-1.5 text-(--color-foreground)">
                  <input
                    type="checkbox"
                    checked={includeArchived}
                    onChange={(e) => {
                      setIncludeArchived(e.target.checked);
                      setPage(1);
                      resetLibraryPages();
                    }}
                  />
                  Include archived
                </label>
              )}
            </div>
          )}
        </section>
      )}

      {/* Content */}
      {activeTab === "all" && searchMode === "inside" ? (
        <section className="min-h-0 flex-1 overflow-y-auto rounded-md border border-(--color-border) bg-(--color-card) p-4">
          {q.trim().length < 3 ? (
            <p className="py-6 text-center text-sm text-(--color-muted-foreground)">
              Enter at least 3 characters to search inside extracted document text.
            </p>
          ) : insideSearchQuery.isLoading ? (
            <div className="space-y-2">
              <div className="h-14 animate-pulse rounded-sm bg-(--color-muted)" />
              <div className="h-14 animate-pulse rounded-sm bg-(--color-muted)" />
            </div>
          ) : (insideSearchQuery.data?.length ?? 0) === 0 ? (
            <p className="py-6 text-center text-sm text-(--color-muted-foreground)">
              No matching text found in visible documents.
            </p>
          ) : (
            <ul className="divide-y divide-(--color-border)">
              {insideSearchQuery.data?.map((hit, idx) => (
                <li
                  key={`${hit.version_id}-${hit.page_no ?? hit.section ?? idx}`}
                  className="flex flex-wrap items-start justify-between gap-3 py-3"
                >
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-2 text-sm">
                      <span className="font-semibold text-(--color-foreground)">
                        {hit.title}
                      </span>
                      {hit.version_status && VERSION_STATUS_CHIP[hit.version_status] && (
                        <span
                          className={`rounded-sm border px-1.5 py-0.5 text-[11px] font-semibold ${VERSION_STATUS_CHIP[hit.version_status].cls}`}
                        >
                          {VERSION_STATUS_CHIP[hit.version_status].label}
                        </span>
                      )}
                      <span className="text-xs text-(--color-muted-foreground)">
                        {hit.owner_label} · v{hit.version_no}
                        {hit.page_no !== null ? ` · Page ${hit.page_no}` : ""}
                        {hit.section ? ` · ${hit.section}` : ""}
                      </span>
                    </div>
                    <p className="text-xs text-(--color-foreground)">
                      {hit.snippet}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setSearchViewer(hit)}
                    className="inline-flex cursor-pointer items-center gap-1 rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 py-1.5 text-xs font-medium text-(--color-foreground) hover:bg-(--color-muted)"
                  >
                    <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                    Open in viewer
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : activeTab === "all" ? (
        <section className="flex min-h-0 flex-1 flex-col">
          <ManagedDocumentsTable
            ownerType={ownerType || "LIBRARY"}
            documents={allDocsQuery.data?.items ?? []}
            isLoading={allDocsQuery.isLoading}
            canWrite={false}
            canArchive={isProcurementOrAdmin}
            showExpiry
            showOwnerColumn
            scrollMode="fill"
            emptyMessage="No documents match your filters."
            onRefresh={() => {
              void allDocsQuery.refetch();
            }}
          />
          {allDocsQuery.data && allDocsQuery.data.total > 0 && (
            <PaginationBar
              page={allDocsQuery.data.page}
              pageSize={allDocsQuery.data.size}
              total={allDocsQuery.data.total}
              itemLabel="documents"
              isFetching={allDocsQuery.isFetching}
              onPageChange={setPage}
              onPageSizeChange={(nextSize) => {
                setPageSize(nextSize);
                setPage(1);
              }}
            />
          )}
        </section>
      ) : (
        <div className="min-h-0 flex-1 space-y-5 overflow-y-auto">
          {LIBRARY_DOC_TYPES.map((libType, index) => {
            const query = libraryQueries[index];
            return (
              <section
                key={libType}
                className="rounded-md border border-(--color-border) bg-(--color-card) p-4"
              >
                <ManagedDocumentsTable
                  title={DOCUMENT_TYPE_LABELS[libType]}
                  ownerType="LIBRARY"
                  documents={
                    query.data?.items.filter((document) => document.doc_type === libType) ?? []
                  }
                  isLoading={query.isLoading}
                  canWrite={false}
                  canArchive={isProcurementOrAdmin}
                  scrollMode="bounded"
                  emptyMessage={`No ${DOCUMENT_TYPE_LABELS[libType].toLowerCase()} documents yet.`}
                  onRefresh={() => {
                    void query.refetch();
                  }}
                />
                {query.data && query.data.total > 0 && (
                  <PaginationBar
                    page={query.data.page}
                    pageSize={query.data.size}
                    total={query.data.total}
                    itemLabel="documents"
                    onPageChange={(nextPage) =>
                      setLibraryPages((current) => ({
                        ...current,
                        [libType]: nextPage,
                      }))
                    }
                    onPageSizeChange={(nextSize) => {
                      setLibraryPageSize(nextSize);
                      resetLibraryPages();
                    }}
                  />
                )}
              </section>
            );
          })}
        </div>
      )}

      {addLibraryOpen && (
        <UploadDocumentModal
          mode="create"
          ownerType="LIBRARY"
          onClose={() => setAddLibraryOpen(false)}
          onSuccess={() => {
            setAddLibraryOpen(false);
            libraryQueries.forEach((query) => void query.refetch());
          }}
        />
      )}

      {searchViewer && (
        <DocumentViewer
          documentId={searchViewer.document_id ?? undefined}
          contractId={
            searchViewer.document_id ? undefined : (searchViewer.contract_id ?? undefined)
          }
          contractTitle={searchViewer.title}
          contractRef={searchViewer.owner_label}
          currentVersionId={searchViewer.version_id}
          initialVersionId={searchViewer.version_id}
          onClose={() => setSearchViewer(null)}
        />
      )}
    </div>
  );
}

import type { UserSummary } from "./auth";
import {
  apiFetch,
  apiFetchBlob,
  createIdempotencyKey,
  withRequestConcurrency,
  type FileStreamResult,
} from "./client";
import type { PaginatedResponse } from "./contracts";

export type DocumentOwnerType = "CONTRACT" | "SUPPLIER" | "LIBRARY";

export type DocumentType =
  | "SOW"
  | "NDA"
  | "ANNEX"
  | "AMENDMENT_LETTER"
  | "CORRESPONDENCE"
  | "OTHER_CONTRACT"
  | "ISO_CERTIFICATE"
  | "INSURANCE_CERTIFICATE"
  | "DATA_PROCESSING_AGREEMENT"
  | "FINANCIAL_STATEMENT"
  | "COMPANY_REGISTRATION"
  | "OTHER_SUPPLIER"
  | "POLICY"
  | "CLAUSE_TEMPLATE"
  | "CONTRACT_TEMPLATE"
  | "DELEGATION_MATRIX";

export type DocumentStatus = "ACTIVE" | "ARCHIVED";

export type ExtractionStatus = "PENDING" | "EXTRACTED" | "NO_TEXT" | "FAILED";

export type DocumentSourceKind = "CONTRACT_VERSION" | "DOCUMENT_VERSION";

export const CONTRACT_DOC_TYPES: DocumentType[] = [
  "SOW",
  "NDA",
  "ANNEX",
  "AMENDMENT_LETTER",
  "CORRESPONDENCE",
  "OTHER_CONTRACT",
];

export const SUPPLIER_DOC_TYPES: DocumentType[] = [
  "ISO_CERTIFICATE",
  "INSURANCE_CERTIFICATE",
  "DATA_PROCESSING_AGREEMENT",
  "FINANCIAL_STATEMENT",
  "COMPANY_REGISTRATION",
  "OTHER_SUPPLIER",
];

export const LIBRARY_DOC_TYPES: DocumentType[] = [
  "POLICY",
  "CLAUSE_TEMPLATE",
  "CONTRACT_TEMPLATE",
  "DELEGATION_MATRIX",
];

export const EXPIRY_REQUIRED_DOC_TYPES = new Set<DocumentType>([
  "ISO_CERTIFICATE",
  "INSURANCE_CERTIFICATE",
]);

export const DOCUMENT_TYPE_LABELS: Record<DocumentType, string> = {
  SOW: "Statement of Work",
  NDA: "NDA",
  ANNEX: "Annex",
  AMENDMENT_LETTER: "Amendment letter",
  CORRESPONDENCE: "Correspondence",
  OTHER_CONTRACT: "Other contract doc",
  ISO_CERTIFICATE: "ISO certificate",
  INSURANCE_CERTIFICATE: "Insurance certificate",
  DATA_PROCESSING_AGREEMENT: "Data processing agreement",
  FINANCIAL_STATEMENT: "Financial statement",
  COMPANY_REGISTRATION: "Company registration",
  OTHER_SUPPLIER: "Other supplier doc",
  POLICY: "Procurement policy",
  CLAUSE_TEMPLATE: "Clause template",
  CONTRACT_TEMPLATE: "Contract template",
  DELEGATION_MATRIX: "Delegation matrix",
};

export interface DocumentVersion {
  id: string;
  version_no: number;
  file_name: string;
  mime_type: string;
  size_bytes: number;
  sha256: string;
  note: string | null;
  uploaded_by: UserSummary;
  uploaded_at: string;
  superseded_at: string | null;
  extraction_status: ExtractionStatus;
  extraction_error: string | null;
}

export interface DocumentListItem {
  id: string;
  owner_type: DocumentOwnerType;
  contract_id: string | null;
  supplier_id: string | null;
  owner_label: string;
  doc_type: DocumentType;
  title: string;
  description: string | null;
  expiry_date: string | null;
  status: DocumentStatus;
  archived_reason: string | null;
  current_version_no: number;
  current_version: DocumentVersion | null;
  created_at: string;
  updated_at: string;
  version: number;
}

export interface DocumentAuditEvent {
  id: string;
  action: string;
  actor_name: string;
  occurred_at: string;
  details: Record<string, unknown>;
}

export interface DocumentDetail extends DocumentListItem {
  versions: DocumentVersion[];
  audit_events: DocumentAuditEvent[];
}

export interface DocumentSearchHit {
  source_kind: DocumentSourceKind;
  document_id: string | null;
  contract_id: string | null;
  version_id: string;
  title: string;
  owner_label: string;
  version_no: number;
  version_status: string | null;
  page_no: number | null;
  section: string | null;
  snippet: string;
}

export interface ListDocumentsParams {
  owner_type?: DocumentOwnerType;
  doc_type?: DocumentType[];
  contract_id?: string;
  supplier_id?: string;
  expiring_within_days?: number;
  include_archived?: boolean;
  q?: string;
  page?: number;
  size?: number;
}

export function fetchDocuments(
  params: ListDocumentsParams = {},
): Promise<PaginatedResponse<DocumentListItem>> {
  const search = new URLSearchParams();
  if (params.owner_type) {
    search.set("owner_type", params.owner_type);
  }
  if (params.doc_type) {
    for (const dt of params.doc_type) {
      search.append("doc_type", dt);
    }
  }
  if (params.contract_id) {
    search.set("contract_id", params.contract_id);
  }
  if (params.supplier_id) {
    search.set("supplier_id", params.supplier_id);
  }
  if (params.expiring_within_days !== undefined) {
    search.set("expiring_within_days", String(params.expiring_within_days));
  }
  if (params.include_archived) {
    search.set("include_archived", "true");
  }
  if (params.q && params.q.trim()) {
    search.set("q", params.q.trim());
  }
  if (params.page !== undefined) {
    search.set("page", String(params.page));
  }
  if (params.size !== undefined) {
    search.set("size", String(params.size));
  }
  const qs = search.toString();
  return apiFetch<PaginatedResponse<DocumentListItem>>(
    `/documents${qs ? `?${qs}` : ""}`,
  );
}

export function fetchDocumentDetail(documentId: string): Promise<DocumentDetail> {
  return apiFetch<DocumentDetail>(`/documents/${documentId}`);
}

export function createDocument(params: {
  owner_type: DocumentOwnerType;
  contract_id?: string;
  supplier_id?: string;
  doc_type: DocumentType;
  title: string;
  description?: string;
  expiry_date?: string;
  note?: string;
  acknowledge_duplicate?: boolean;
  file: File;
}): Promise<DocumentDetail> {
  const formData = new FormData();
  formData.append("owner_type", params.owner_type);
  if (params.contract_id) {
    formData.append("contract_id", params.contract_id);
  }
  if (params.supplier_id) {
    formData.append("supplier_id", params.supplier_id);
  }
  formData.append("doc_type", params.doc_type);
  formData.append("title", params.title);
  if (params.description && params.description.trim()) {
    formData.append("description", params.description.trim());
  }
  if (params.expiry_date) {
    formData.append("expiry_date", params.expiry_date);
  }
  if (params.note && params.note.trim()) {
    formData.append("note", params.note.trim());
  }
  if (params.acknowledge_duplicate) {
    formData.append("acknowledge_duplicate", "true");
  }
  formData.append("file", params.file);

  return withRequestConcurrency(
    { idempotencyKey: createIdempotencyKey() },
    () =>
      apiFetch<DocumentDetail>("/documents", {
        method: "POST",
        body: formData,
      }),
  );
}

export function uploadDocumentVersion(
  documentId: string,
  version: number,
  params: {
    file: File;
    note?: string;
    acknowledge_duplicate?: boolean;
  },
): Promise<DocumentVersion> {
  const formData = new FormData();
  formData.append("file", params.file);
  if (params.note && params.note.trim()) {
    formData.append("note", params.note.trim());
  }
  if (params.acknowledge_duplicate) {
    formData.append("acknowledge_duplicate", "true");
  }
  return withRequestConcurrency(
    { ifMatch: version, idempotencyKey: createIdempotencyKey() },
    () =>
      apiFetch<DocumentVersion>(`/documents/${documentId}/versions`, {
        method: "POST",
        body: formData,
      }),
  );
}

export function updateDocument(
  documentId: string,
  version: number,
  payload: { title?: string; description?: string | null; expiry_date?: string | null },
): Promise<DocumentDetail> {
  return withRequestConcurrency({ ifMatch: version }, () =>
    apiFetch<DocumentDetail>(`/documents/${documentId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  );
}

export function archiveDocument(
  documentId: string,
  version: number,
  reason: string,
): Promise<DocumentDetail> {
  return withRequestConcurrency({ ifMatch: version }, () =>
    apiFetch<DocumentDetail>(`/documents/${documentId}/archive`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),
  );
}

export function fetchDocumentVersionFile(
  documentId: string,
  versionId: string,
): Promise<FileStreamResult> {
  return apiFetchBlob(`/documents/${documentId}/versions/${versionId}/file`);
}

export function searchInsideDocuments(
  q: string,
  limit = 25,
): Promise<DocumentSearchHit[]> {
  return apiFetch<DocumentSearchHit[]>(
    `/documents/search?q=${encodeURIComponent(q.trim())}&limit=${limit}`,
  );
}

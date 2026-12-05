import { apiFetch } from "./client";

export type RagSourceKind = "CONTRACT_VERSION" | "DOCUMENT_VERSION";

export interface RagQueryRequest {
  question: string;
  contract_id?: string | null;
  supplier_id?: string | null;
}

export interface RagCitation {
  n: number;
  source_kind: RagSourceKind;
  contract_id: string | null;
  contract_ref: string | null;
  document_id: string | null;
  title: string;
  owner_label: string;
  version_id: string;
  version_no: number;
  version_status: string;
  page_no: number | null;
  section: string | null;
  snippet: string;
  score: number;
}

export interface RagQueryResponse {
  found: boolean;
  mode: "hybrid" | "keyword";
  answer: string;
  answer_kind: "extractive" | "generated";
  reason?: string | null;
  citations: RagCitation[];
}

export async function queryKnowledge(
  payload: RagQueryRequest,
): Promise<RagQueryResponse> {
  return apiFetch<RagQueryResponse>("/rag/query", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

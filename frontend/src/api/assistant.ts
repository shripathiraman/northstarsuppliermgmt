import { apiFetch } from "./client";
import type { RagQueryResponse } from "./knowledge";

export interface AssistantScope {
  type: "contract" | "supplier";
  id: string;
}

export interface AssistantTurnRequest {
  questions: string[];
  scope?: AssistantScope | null;
}

export interface AssistantToolCall {
  name: string;
  args: Record<string, unknown>;
}

export interface AssistantDataResult {
  kind: string;
  items: Record<string, unknown>[];
  total: number;
  link?: string | null;
  message?: string | null;
}

export interface AssistantRefusal {
  reason_code: "WRITE_REQUEST" | "OUT_OF_SCOPE";
  message: string;
  link_label: string;
  link_path: string;
}

export interface AssistantTurnResponse {
  route: "rag" | "tool" | "refuse";
  router: "groq" | "rules";
  standalone_question: string;
  tool?: AssistantToolCall | null;
  rag?: RagQueryResponse | null;
  data?: AssistantDataResult | null;
  refusal?: AssistantRefusal | null;
}

export async function sendAssistantTurn(
  payload: AssistantTurnRequest,
): Promise<AssistantTurnResponse> {
  return apiFetch<AssistantTurnResponse>("/assistant/turn", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

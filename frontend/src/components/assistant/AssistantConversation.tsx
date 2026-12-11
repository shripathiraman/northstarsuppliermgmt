import {
  AlertCircle,
  ArrowRight,
  BookOpen,
  Building2,
  FileText,
  RefreshCw,
  Send,
  ShieldAlert,
} from "lucide-react";
import {
  useEffect,
  useRef,
  useState,
  type KeyboardEvent,
  type RefObject,
} from "react";
import type {
  AssistantDataResult,
  AssistantRefusal,
  AssistantTurnResponse,
  ContractStatus,
  RagCitation,
} from "../../api";
import { formatContractStatus, formatDate } from "../../utils/format";

export interface AssistantMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  standaloneQuestion?: string;
  response?: AssistantTurnResponse;
}

export const ASSISTANT_SUGGESTED_PROMPTS = [
  "What is due for renewal in the next 60 days?",
  "What is awaiting my review?",
  "What is the notice period for NS-2026-0001?",
  "Which supplier certificates expire soon?",
];

/** AC-22.18: suggestions for a contract-scoped panel name only that contract. */
export function contractScopedPrompts(contractRef: string): string[] {
  return [
    `What is the notice period for ${contractRef}?`,
    `What does ${contractRef} say about termination?`,
    "What is awaiting my review?",
  ];
}

interface AssistantConversationProps {
  messages: AssistantMessage[];
  loading: boolean;
  error: string | null;
  onSend: (question: string) => void;
  onRetry: () => void;
  onOpenCitation: (citation: RagCitation) => void;
  onNavigateContract: (contractId: string) => void;
  onNavigateSupplier: (supplierId: string) => void;
  onNavigatePath: (path: string) => void;
  inputRef?: RefObject<HTMLTextAreaElement | null>;
  /** Contract ref of the active contract scope; switches the suggested prompts. */
  scopeContractRef?: string;
}

function formatCitationLabel(cit: RagCitation): string {
  const status =
    cit.version_status === "SIGNED"
      ? "Signed"
      : cit.version_status === "APPROVED"
        ? "Approved"
        : cit.version_status === "DRAFT"
          ? "Draft"
          : "Active";
  const kind = cit.source_kind === "CONTRACT_VERSION" ? "Agreement" : cit.title;
  const parts = [cit.owner_label, `${kind} v${cit.version_no}`, status];
  if (cit.section) parts.push(cit.section);
  if (cit.page_no != null) parts.push(`p.${cit.page_no}`);
  return parts.join(" · ");
}

function DataRenderer({
  data,
  onSend,
  onNavigateContract,
  onNavigateSupplier,
  onNavigatePath,
}: {
  data: AssistantDataResult;
  onSend: (q: string) => void;
  onNavigateContract: (id: string) => void;
  onNavigateSupplier: (id: string) => void;
  onNavigatePath: (path: string) => void;
}) {
  if (data.kind === "not_found") {
    return (
      <div className="flex items-start gap-2 rounded-sm border border-(--color-border) bg-(--color-surface-subtle) p-3 text-xs text-(--color-foreground)">
        <BookOpen className="mt-0.5 h-4 w-4 shrink-0 text-(--color-muted-foreground)" aria-hidden="true" />
        <span>{data.message || "No matching records you can access."}</span>
      </div>
    );
  }

  if (data.kind === "candidates") {
    return (
      <div className="space-y-2">
        {data.message && (
          <p className="text-xs font-medium text-(--color-muted-foreground)">{data.message}</p>
        )}
        <div className="flex flex-wrap gap-1.5">
          {data.items.map((item, idx) => {
            const ref = String(item.contract_ref ?? item.supplier_code ?? "");
            const label = String(item.title ?? item.name ?? ref);
            const prompt = item.contract_ref
              ? `Show contract ${ref}`
              : `Show supplier ${ref}`;
            return (
              <button
                key={`${ref}-${idx}`}
                type="button"
                onClick={() => onSend(prompt)}
                className="cursor-pointer rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 py-1 text-left text-xs font-medium text-(--color-accent-text) hover:border-(--color-accent) hover:bg-(--color-accent-subtle) focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
              >
                {ref} · {label}
              </button>
            );
          })}
        </div>
      </div>
    );
  }

  if (data.kind === "contract" && data.items[0]) {
    const c = data.items[0];
    const id = String(c.id ?? "");
    return (
      <div className="space-y-2 rounded-sm border border-(--color-border) bg-(--color-card) p-3 text-xs">
        <div className="flex items-center justify-between gap-2">
          <span className="font-bold text-(--color-foreground)">
            {String(c.contract_ref ?? "")} · {String(c.title ?? "")}
          </span>
          {typeof c.status === "string" && (
            <span className="rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-1.5 py-0.5 text-[11px] font-semibold">
              {formatContractStatus(c.status as ContractStatus, false)}
            </span>
          )}
        </div>
        <div className="grid grid-cols-1 gap-1 text-(--color-muted-foreground) sm:grid-cols-2">
          <span>Supplier: {String(c.supplier_name ?? "–")}</span>
          <span>
            Notice deadline:{" "}
            {typeof c.notice_deadline === "string" ? formatDate(c.notice_deadline) : "–"}
          </span>
          <span>Days to notice: {String(c.days_to_notice ?? "–")}</span>
        </div>
        {id && (
          <button
            type="button"
            onClick={() => onNavigateContract(id)}
            className="inline-flex cursor-pointer items-center gap-1 font-semibold text-(--color-accent-text) hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
          >
            Open contract <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        )}
      </div>
    );
  }

  if (data.kind === "supplier" && data.items[0]) {
    const overview = data.items[0];
    const sup = (overview.supplier as Record<string, unknown> | undefined) ?? overview;
    const id = String(sup.id ?? "");
    return (
      <div className="space-y-2 rounded-sm border border-(--color-border) bg-(--color-card) p-3 text-xs">
        <div className="flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 font-bold text-(--color-foreground)">
            <Building2 className="h-3.5 w-3.5 text-(--color-muted-foreground)" aria-hidden="true" />
            {String(sup.supplier_code ?? "")} · {String(sup.name ?? "")}
          </span>
          <span className="rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-1.5 py-0.5 text-[11px] font-semibold">
            {String(sup.status ?? "")}
          </span>
        </div>
        <div className="text-(--color-muted-foreground)">
          Risk: {String(sup.risk_rating ?? "–")} · Live contracts:{" "}
          {String(overview.live_contract_count ?? sup.visible_contract_count ?? 0)}
        </div>
        {id && (
          <button
            type="button"
            onClick={() => onNavigateSupplier(id)}
            className="inline-flex cursor-pointer items-center gap-1 font-semibold text-(--color-accent-text) hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
          >
            Open supplier <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        )}
      </div>
    );
  }

  // Table renderer for due_renewals, pending_reviews, expiring_compliance
  if (data.items.length === 0) {
    return (
      <p className="text-xs text-(--color-muted-foreground)">
        No matching items found in your accessible records.
      </p>
    );
  }

  return (
    <div className="space-y-2">
      <div className="overflow-x-auto rounded-sm border border-(--color-border)">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-(--color-border) bg-(--color-surface-subtle) text-[11px] font-semibold text-(--color-muted-foreground)">
            <tr>
              <th className="px-2.5 py-1.5">Item</th>
              <th className="px-2.5 py-1.5">Detail</th>
              <th className="px-2.5 py-1.5 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-(--color-border) bg-(--color-card)">
            {data.items.slice(0, 8).map((item, idx) => {
              const contractId =
                item.contract_id != null
                  ? String(item.contract_id)
                  : data.kind === "pending_reviews" && item.id != null
                    ? String(item.id)
                    : null;
              const supplierId =
                item.supplier_id != null ? String(item.supplier_id) : null;
              const label = String(
                item.contract_ref ?? item.title ?? item.supplier_name ?? "Record",
              );
              const detail =
                data.kind === "due_renewals"
                  ? `${String(item.days_to_notice ?? "?")}d · ${String(item.cycle_status ?? "No cycle")}`
                  : data.kind === "expiring_compliance"
                    ? `Expires ${String(item.expiry_date ?? "–")}`
                    : String(item.title ?? item.status ?? "");
              return (
                <tr key={`${label}-${idx}`}>
                  <td className="px-2.5 py-1.5 font-medium text-(--color-foreground)">
                    {label}
                  </td>
                  <td className="px-2.5 py-1.5 text-(--color-muted-foreground)">
                    {detail}
                  </td>
                  <td className="px-2.5 py-1.5 text-right">
                    {contractId ? (
                      <button
                        type="button"
                        onClick={() => onNavigateContract(contractId)}
                        className="cursor-pointer font-semibold text-(--color-accent-text) hover:underline"
                      >
                        Open
                      </button>
                    ) : supplierId ? (
                      <button
                        type="button"
                        onClick={() => onNavigateSupplier(supplierId)}
                        className="cursor-pointer font-semibold text-(--color-accent-text) hover:underline"
                      >
                        Supplier
                      </button>
                    ) : (
                      <button
                        type="button"
                        onClick={() => onNavigatePath(data.link ?? "/documents")}
                        className="cursor-pointer font-semibold text-(--color-accent-text) hover:underline"
                      >
                        View
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {data.total > 8 && (
        <p className="text-[11px] text-(--color-muted-foreground)">
          Showing 8 of {data.total} results.
        </p>
      )}
    </div>
  );
}

function RefusalRenderer({
  refusal,
  onNavigatePath,
}: {
  refusal: AssistantRefusal;
  onNavigatePath: (path: string) => void;
}) {
  return (
    <div className="space-y-2 rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) p-3 text-xs text-(--color-warning-fg)">
      <div className="flex items-start gap-2">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
        <p className="font-medium">{refusal.message}</p>
      </div>
      <button
        type="button"
        onClick={() => onNavigatePath(refusal.link_path)}
        className="inline-flex cursor-pointer items-center gap-1 font-semibold underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
      >
        {refusal.link_label} <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
      </button>
    </div>
  );
}

export function AssistantConversation({
  messages,
  loading,
  error,
  onSend,
  onRetry,
  onOpenCitation,
  onNavigateContract,
  onNavigateSupplier,
  onNavigatePath,
  inputRef,
  scopeContractRef,
}: AssistantConversationProps) {
  const suggestedPrompts = scopeContractRef
    ? contractScopedPrompts(scopeContractRef)
    : ASSISTANT_SUGGESTED_PROMPTS;
  const [draft, setDraft] = useState("");
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (typeof endRef.current?.scrollIntoView === "function") {
      endRef.current.scrollIntoView({ behavior: "auto" });
    }
  }, [messages.length, loading]);

  function submitDraft() {
    const trimmed = draft.trim();
    if (!trimmed || loading) return;
    setDraft("");
    onSend(trimmed);
  }

  function handleKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submitDraft();
    }
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex-1 space-y-3 overflow-y-auto p-4">
        {messages.length === 0 && !loading && (
          <div className="space-y-3 py-4">
            <p className="text-xs font-medium text-(--color-muted-foreground)">
              Ask about renewal deadlines, pending reviews, supplier risk, or clauses in your documents:
            </p>
            <div className="flex flex-col gap-1.5">
              {suggestedPrompts.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => onSend(prompt)}
                  className="cursor-pointer rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-3 py-2 text-left text-xs font-medium text-(--color-foreground) transition hover:border-(--color-accent) hover:text-(--color-accent-text) focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((msg, idx) => {
          const isLastAssistant =
            msg.role === "assistant" && idx === messages.length - 1;
          if (msg.role === "user") {
            return (
              <div key={msg.id} className="flex flex-col items-end gap-1">
                <div className="max-w-[85%] rounded-sm bg-(--color-accent) px-3 py-2 text-sm text-(--color-on-accent)">
                  <p className="whitespace-pre-wrap">{msg.text}</p>
                </div>
                {msg.standaloneQuestion &&
                  msg.standaloneQuestion.trim() !== msg.text.trim() && (
                    <span className="text-[11px] text-(--color-muted-foreground)">
                      Searched for: {msg.standaloneQuestion}
                    </span>
                  )}
              </div>
            );
          }

          const resp = msg.response;
          return (
            <div
              key={msg.id}
              aria-live={isLastAssistant ? "polite" : undefined}
              className="max-w-[95%] space-y-2 rounded-sm border border-(--color-border) bg-(--color-background) p-3 text-sm text-(--color-foreground)"
            >
              {resp?.rag && (
                <div className="space-y-2">
                  <p className="whitespace-pre-line text-sm leading-relaxed">
                    {resp.rag.answer}
                  </p>
                  {!resp.rag.found && (
                    <p className="text-xs text-(--color-muted-foreground)">
                      Only documents you can access are searched.
                    </p>
                  )}
                  {resp.rag.citations.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 border-t border-(--color-border) pt-2">
                      {resp.rag.citations.map((cit) => {
                        const label = formatCitationLabel(cit);
                        return (
                          <button
                            key={`${cit.version_id}-${cit.n}`}
                            type="button"
                            onClick={() => onOpenCitation(cit)}
                            aria-label={`Open source [${cit.n}]: ${label}`}
                            className="inline-flex cursor-pointer items-center gap-1 rounded-sm border border-(--color-border) bg-(--color-card) px-2 py-1 text-left text-[11px] font-medium text-(--color-accent-text) hover:border-(--color-accent) hover:bg-(--color-accent-subtle) focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
                          >
                            <FileText className="h-3 w-3 shrink-0" aria-hidden="true" />
                            <span className="font-bold">[{cit.n}]</span>
                            <span>{label}</span>
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
              )}

              {resp?.data && (
                <DataRenderer
                  data={resp.data}
                  onSend={onSend}
                  onNavigateContract={onNavigateContract}
                  onNavigateSupplier={onNavigateSupplier}
                  onNavigatePath={onNavigatePath}
                />
              )}

              {resp?.refusal && (
                <RefusalRenderer
                  refusal={resp.refusal}
                  onNavigatePath={onNavigatePath}
                />
              )}
            </div>
          );
        })}

        {loading && (
          <div
            role="status"
            aria-label="Assistant is thinking"
            className="flex items-center gap-2 rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-3 py-2 text-xs text-(--color-muted-foreground)"
          >
            <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-(--color-accent) motion-reduce:animate-none" />
            <span>Searching your accessible Northstar data...</span>
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="flex items-center justify-between gap-2 rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-3 py-2 text-xs text-(--color-danger-fg)"
          >
            <span className="flex items-center gap-1.5">
              <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
              {error}
            </span>
            <button
              type="button"
              onClick={onRetry}
              className="inline-flex cursor-pointer items-center gap-1 font-semibold underline"
            >
              <RefreshCw className="h-3 w-3" aria-hidden="true" />
              Retry
            </button>
          </div>
        )}

        <div ref={endRef} />
      </div>

      {/* Composer */}
      <div className="border-t border-(--color-border) bg-(--color-card) p-3">
        <div className="flex items-end gap-2">
          <label htmlFor="assistant-composer-input" className="sr-only">
            Message Northstar Assistant
          </label>
          <textarea
            ref={inputRef}
            id="assistant-composer-input"
            rows={2}
            maxLength={500}
            value={draft}
            disabled={loading}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask a question... (Enter to send, Shift+Enter for new line)"
            className="min-h-[44px] flex-1 resize-none rounded-sm border border-(--color-border) bg-(--color-background) px-3 py-2 text-sm text-(--color-foreground) placeholder:text-(--color-muted-foreground) disabled:opacity-60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
          />
          <button
            type="button"
            onClick={submitDraft}
            disabled={loading || draft.trim().length === 0}
            aria-label="Send message"
            className="inline-flex h-10 cursor-pointer items-center justify-center rounded-sm bg-(--color-accent) px-3 text-(--color-on-accent) transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
          >
            <Send className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
        <div className="mt-1 flex items-center justify-between text-[11px] text-(--color-muted-foreground)">
          <span>{draft.length}/500</span>
          <span>Ctrl + / to toggle</span>
        </div>
      </div>
    </div>
  );
}

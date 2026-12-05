import {
  AlertCircle,
  BookOpen,
  FileText,
  Search,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { useState, type FormEvent } from "react";
import {
  ApiError,
  queryKnowledge,
  type RagCitation,
  type RagQueryResponse,
} from "../../api";

interface AskPanelProps {
  contractId?: string;
  contractRef?: string;
  compact?: boolean;
  onOpenCitation: (citation: RagCitation) => void;
}

const GLOBAL_SUGGESTIONS = [
  "What is the notice period for the Apex IT support contract?",
  "When is Finance review mandatory in the delegation matrix?",
  "What are the standard Net 30 payment and uplift terms?",
  "What notice is required for convenience termination in policy?",
];

const CONTRACT_SUGGESTIONS = [
  "What is the notice period?",
  "What are the payment and uplift terms?",
  "What is the liability cap?",
  "What are the termination conditions?",
];

function formatCitationChipLabel(cit: RagCitation): string {
  const statusLabel =
    cit.version_status === "SIGNED"
      ? "Signed"
      : cit.version_status === "APPROVED"
        ? "Approved"
        : cit.version_status === "DRAFT"
          ? "Draft"
          : "Active";
  const kindLabel =
    cit.source_kind === "CONTRACT_VERSION" ? "Agreement" : cit.title;
  const parts = [
    cit.owner_label,
    `${kindLabel} v${cit.version_no}`,
    statusLabel,
  ];
  if (cit.section) parts.push(cit.section);
  if (cit.page_no != null) parts.push(`p.${cit.page_no}`);
  return parts.join(" · ");
}

export function AskPanel({
  contractId,
  contractRef,
  compact = false,
  onOpenCitation,
}: AskPanelProps) {
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<RagQueryResponse | null>(null);

  const suggestions = contractId ? CONTRACT_SUGGESTIONS : GLOBAL_SUGGESTIONS;

  async function runQuery(text: string) {
    const trimmed = text.trim();
    if (trimmed.length < 3) {
      setError("Please enter at least 3 characters.");
      return;
    }
    setError(null);
    setLoading(true);
    try {
      const res = await queryKnowledge({
        question: trimmed,
        contract_id: contractId ?? null,
      });
      setResult(res);
    } catch (err) {
      setResult(null);
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Unable to search documents right now.");
      }
    } finally {
      setLoading(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void runQuery(question);
  }

  function handleSuggestionClick(q: string) {
    setQuestion(q);
    void runQuery(q);
  }

  return (
    <section
      aria-label={
        contractRef
          ? `Ask about ${contractRef}`
          : "Ask Northstar contract knowledge assistant"
      }
      className={`rounded-sm border border-(--color-border) bg-(--color-card) ${
        compact ? "p-4" : "p-6"
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Sparkles
            className="h-4 w-4 text-(--color-accent-text)"
            aria-hidden="true"
          />
          <h2 className="text-base font-bold text-(--color-foreground)">
            {contractRef
              ? `Ask about ${contractRef}`
              : "Ask Northstar"}
          </h2>
        </div>
        {result && (
          <div className="flex items-center gap-1.5">
            <span className="inline-flex items-center rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-2 py-0.5 text-[11px] font-semibold text-(--color-muted-foreground)">
              {result.mode === "hybrid" ? "Hybrid" : "Keyword"}
            </span>
            <span className="inline-flex items-center rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-2 py-0.5 text-[11px] font-semibold text-(--color-muted-foreground)">
              {result.answer_kind === "generated" ? "Generated" : "Extractive"}
            </span>
          </div>
        )}
      </div>

      <form onSubmit={handleSubmit} className="mt-3 flex flex-col gap-2 sm:flex-row">
        <label htmlFor={contractId ? `ask-input-${contractId}` : "ask-input-global"} className="sr-only">
          Ask a question about your contracts and policies
        </label>
        <div className="relative flex-1">
          <Search
            className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-(--color-muted-foreground)"
            aria-hidden="true"
          />
          <input
            id={contractId ? `ask-input-${contractId}` : "ask-input-global"}
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            minLength={3}
            maxLength={500}
            placeholder={
              contractRef
                ? `Ask about clauses, notice, or terms in ${contractRef}...`
                : "Ask about notice periods, thresholds, clauses, or policies..."
            }
            className="w-full rounded-sm border border-(--color-border) bg-(--color-background) py-2 pr-3 pl-9 text-sm text-(--color-foreground) placeholder:text-(--color-muted-foreground) focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
          />
        </div>
        <button
          type="submit"
          disabled={loading}
          className="inline-flex cursor-pointer items-center justify-center gap-2 rounded-sm bg-(--color-accent) px-4 py-2 text-sm font-semibold text-(--color-on-accent) transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
        >
          {loading ? "Searching..." : "Ask"}
        </button>
      </form>

      {/* Suggested questions */}
      <div className="mt-3 flex flex-wrap gap-1.5" aria-label="Suggested questions">
        {suggestions.map((s) => (
          <button
            key={s}
            type="button"
            onClick={() => handleSuggestionClick(s)}
            className="cursor-pointer rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-2.5 py-1 text-left text-xs font-medium text-(--color-foreground) transition hover:border-(--color-accent) hover:text-(--color-accent-text) focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
          >
            {s}
          </button>
        ))}
      </div>

      {/* Live answer region */}
      <div aria-live="polite" className="mt-4">
        {loading && (
          <div
            role="status"
            aria-label="Searching authorized documents"
            className="space-y-2 rounded-sm border border-(--color-border) bg-(--color-surface-subtle) p-4"
          >
            <div className="h-4 w-3/4 animate-pulse rounded-sm bg-(--color-muted)" />
            <div className="h-4 w-1/2 animate-pulse rounded-sm bg-(--color-muted)" />
          </div>
        )}

        {!loading && error && (
          <div
            role="alert"
            className="flex items-center gap-2 rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-4 py-3 text-sm text-(--color-danger-fg)"
          >
            <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        {!loading && !error && result && !result.found && (
          <div className="rounded-sm border border-(--color-border) bg-(--color-surface-subtle) p-4">
            <div className="flex items-start gap-2.5">
              <BookOpen
                className="mt-0.5 h-4 w-4 shrink-0 text-(--color-muted-foreground)"
                aria-hidden="true"
              />
              <div>
                <p className="text-sm font-semibold text-(--color-foreground)">
                  {result.answer}
                </p>
                <p className="mt-1 text-xs text-(--color-muted-foreground)">
                  Only documents you can access are searched.
                </p>
              </div>
            </div>
          </div>
        )}

        {!loading && !error && result && result.found && (
          <div className="space-y-3 rounded-sm border border-(--color-border) bg-(--color-background) p-4">
            <p className="whitespace-pre-line text-sm leading-relaxed text-(--color-foreground)">
              {result.answer}
            </p>

            {result.citations.length > 0 && (
              <div className="border-t border-(--color-border) pt-3">
                <div className="mb-2 text-[11px] font-bold tracking-wider text-(--color-muted-foreground) uppercase">
                  Sources ({result.citations.length})
                </div>
                <div className="flex flex-wrap gap-2">
                  {result.citations.map((cit) => {
                    const label = formatCitationChipLabel(cit);
                    return (
                      <button
                        key={`${cit.version_id}-${cit.n}`}
                        type="button"
                        onClick={() => onOpenCitation(cit)}
                        aria-label={`Open source [${cit.n}]: ${label}`}
                        className="inline-flex cursor-pointer items-center gap-1.5 rounded-sm border border-(--color-accent-subtle-border,var(--color-border)) bg-(--color-card) px-2.5 py-1.5 text-left text-xs font-medium text-(--color-accent-text) transition hover:border-(--color-accent) hover:bg-(--color-accent-subtle) focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
                      >
                        <FileText className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                        <span className="font-bold">[{cit.n}]</span>
                        <span>{label}</span>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      <footer className="mt-4 flex items-center gap-1.5 border-t border-(--color-border) pt-3 text-xs text-(--color-muted-foreground)">
        <ShieldCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <span>
          Answers quote your documents. Northstar&apos;s assistant never approves, signs or renews.
        </span>
      </footer>
    </section>
  );
}

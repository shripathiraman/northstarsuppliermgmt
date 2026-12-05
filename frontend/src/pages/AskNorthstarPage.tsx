import { RotateCcw, ShieldCheck } from "lucide-react";
import { useState } from "react";
import type { RagCitation } from "../api";
import {
  AssistantConversation,
  type AssistantMessage,
} from "../components/assistant/AssistantConversation";
import { DocumentViewer } from "../components/contracts/DocumentViewer";

interface AskNorthstarPageProps {
  messages: AssistantMessage[];
  loading: boolean;
  error: string | null;
  lastRouter: "groq" | "rules" | null;
  onNewChat: () => void;
  onSend: (question: string) => void;
  onRetry: () => void;
  onNavigateContract: (contractId: string) => void;
  onNavigateSupplier: (supplierId: string) => void;
  onNavigatePath: (path: string) => void;
}

export function AskNorthstarPage({
  messages,
  loading,
  error,
  lastRouter,
  onNewChat,
  onSend,
  onRetry,
  onNavigateContract,
  onNavigateSupplier,
  onNavigatePath,
}: AskNorthstarPageProps) {
  const [activeCitation, setActiveCitation] = useState<RagCitation | null>(null);

  return (
    <div className="mx-auto flex min-h-0 w-full max-w-4xl flex-1 flex-col p-4 sm:p-6">
      <header className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold text-(--color-foreground)">
            Ask Northstar
          </h1>
          <p className="mt-1 text-sm text-(--color-muted-foreground)">
            Ask follow-up questions across your accessible documents, renewal deadlines, pending reviews, and supplier compliance.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {lastRouter && (
            <span className="rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-2 py-0.5 text-xs font-semibold text-(--color-muted-foreground)">
              {lastRouter === "groq" ? "AI routing" : "Rules"}
            </span>
          )}
          <button
            type="button"
            onClick={onNewChat}
            className="inline-flex cursor-pointer items-center gap-1 rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 py-1.5 text-xs font-medium text-(--color-foreground) hover:bg-(--color-surface-subtle)"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            New chat
          </button>
        </div>
      </header>

      <div className="flex min-h-[460px] flex-1 flex-col overflow-hidden rounded-sm border border-(--color-border) bg-(--color-card)">
        <AssistantConversation
          messages={messages}
          loading={loading}
          error={error}
          onSend={onSend}
          onRetry={onRetry}
          onOpenCitation={setActiveCitation}
          onNavigateContract={onNavigateContract}
          onNavigateSupplier={onNavigateSupplier}
          onNavigatePath={onNavigatePath}
        />
        <footer className="flex items-center gap-1.5 border-t border-(--color-border) bg-(--color-surface-subtle) px-4 py-2 text-xs text-(--color-muted-foreground)">
          <ShieldCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>
            Answers come from your documents and data you can access. The assistant never approves, signs or renews.
          </span>
        </footer>
      </div>

      {activeCitation && (
        <DocumentViewer
          contractId={
            activeCitation.source_kind === "CONTRACT_VERSION"
              ? activeCitation.contract_id ?? undefined
              : undefined
          }
          documentId={
            activeCitation.source_kind === "DOCUMENT_VERSION"
              ? activeCitation.document_id ?? undefined
              : undefined
          }
          contractTitle={activeCitation.title}
          contractRef={
            activeCitation.contract_ref ?? activeCitation.owner_label
          }
          currentVersionId={activeCitation.version_id}
          initialVersionId={activeCitation.version_id}
          initialPage={activeCitation.page_no}
          onClose={() => setActiveCitation(null)}
        />
      )}
    </div>
  );
}

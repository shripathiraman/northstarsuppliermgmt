import { RotateCcw, ShieldCheck, Sparkles, X } from "lucide-react";
import { useEffect, useRef } from "react";
import type { AssistantScope, RagCitation } from "../../api";
import {
  AssistantConversation,
  type AssistantMessage,
} from "./AssistantConversation";

export interface ActiveScopeChip {
  scope: AssistantScope;
  label: string;
}

interface AssistantPanelProps {
  open: boolean;
  messages: AssistantMessage[];
  loading: boolean;
  error: string | null;
  lastRouter: "groq" | "rules" | null;
  activeScope: ActiveScopeChip | null;
  onClearScope: () => void;
  onClose: () => void;
  onDismiss?: () => void;
  onNewChat: () => void;
  onSend: (question: string) => void;
  onRetry: () => void;
  onOpenCitation: (citation: RagCitation) => void;
  onNavigateContract: (contractId: string) => void;
  onNavigateSupplier: (supplierId: string) => void;
  onNavigatePath: (path: string) => void;
}

export function AssistantPanel({
  open,
  messages,
  loading,
  error,
  lastRouter,
  activeScope,
  onClearScope,
  onClose,
  onDismiss,
  onNewChat,
  onSend,
  onRetry,
  onOpenCitation,
  onNavigateContract,
  onNavigateSupplier,
  onNavigatePath,
}: AssistantPanelProps) {
  const panelRef = useRef<HTMLElement | null>(null);
  const inputRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    if (open) {
      inputRef.current?.focus();
    }
  }, [open]);

  useEffect(() => {
    if (!open) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        onClose();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  useEffect(() => {
    if (!open) return;

    function onPointerDown(event: PointerEvent) {
      const target = event.target;
      if (target instanceof Node && !panelRef.current?.contains(target)) {
        (onDismiss ?? onClose)();
      }
    }

    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open, onClose, onDismiss]);

  if (!open) return null;

  return (
    <aside
      ref={panelRef}
      aria-label="Northstar Assistant"
      className="fixed inset-y-0 right-0 z-40 flex w-full flex-col border-l border-(--color-border) bg-(--color-card) shadow-lg md:w-[420px]"
    >
      <header className="flex items-center justify-between gap-2 border-b border-(--color-border) px-4 py-3">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-(--color-accent-text)" aria-hidden="true" />
          <h2 className="text-sm font-bold text-(--color-foreground)">
            Northstar Assistant
          </h2>
          {lastRouter && (
            <span className="rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-1.5 py-0.5 text-[11px] font-semibold text-(--color-muted-foreground)">
              {lastRouter === "groq" ? "AI routing" : "Rules"}
            </span>
          )}
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={onNewChat}
            title="New chat"
            className="inline-flex cursor-pointer items-center gap-1 rounded-sm px-2 py-1 text-xs font-medium text-(--color-muted-foreground) hover:bg-(--color-surface-subtle) hover:text-(--color-foreground) focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            New chat
          </button>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close assistant"
            className="inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-sm text-(--color-muted-foreground) hover:bg-(--color-surface-subtle) hover:text-(--color-foreground) focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      </header>

      {activeScope && (
        <div className="flex items-center justify-between border-b border-(--color-border) bg-(--color-surface-subtle) px-4 py-1.5 text-xs">
          <span className="font-medium text-(--color-foreground)">
            Scope: {activeScope.label}
          </span>
          <button
            type="button"
            onClick={onClearScope}
            aria-label="Remove scope"
            className="inline-flex cursor-pointer items-center gap-1 text-(--color-muted-foreground) hover:text-(--color-foreground)"
          >
            <X className="h-3 w-3" aria-hidden="true" />
            Clear
          </button>
        </div>
      )}

      <AssistantConversation
        messages={messages}
        loading={loading}
        error={error}
        onSend={onSend}
        onRetry={onRetry}
        onOpenCitation={onOpenCitation}
        onNavigateContract={onNavigateContract}
        onNavigateSupplier={onNavigateSupplier}
        onNavigatePath={onNavigatePath}
        inputRef={inputRef}
        scopeContractRef={
          activeScope?.scope.type === "contract" ? activeScope.label : undefined
        }
      />

      <footer className="flex items-center gap-1.5 border-t border-(--color-border) bg-(--color-surface-subtle) px-4 py-2 text-[11px] text-(--color-muted-foreground)">
        <ShieldCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <span>
          Answers come from your documents and data you can access. The assistant never approves, signs or renews.
        </span>
      </footer>
    </aside>
  );
}

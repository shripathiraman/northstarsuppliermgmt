import { MessageSquare } from "lucide-react";
import type { RefObject } from "react";

interface AssistantLauncherProps {
  open: boolean;
  onClick: () => void;
  buttonRef?: RefObject<HTMLButtonElement | null>;
}

export function AssistantLauncher({
  open,
  onClick,
  buttonRef,
}: AssistantLauncherProps) {
  return (
    <button
      ref={buttonRef}
      type="button"
      onClick={onClick}
      aria-haspopup="dialog"
      aria-expanded={open}
      aria-label="Assistant"
      className="fixed right-5 bottom-5 z-30 inline-flex cursor-pointer items-center gap-2 rounded-sm bg-(--color-accent) px-4 py-2.5 text-sm font-semibold text-(--color-on-accent) shadow-lg transition hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
    >
      <MessageSquare className="h-4 w-4" aria-hidden="true" />
      <span>Assistant</span>
    </button>
  );
}

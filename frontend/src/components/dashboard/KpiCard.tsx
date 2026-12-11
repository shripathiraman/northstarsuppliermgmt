import { ChevronRight, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

export type KpiTone = "neutral" | "danger" | "accent" | "warning";

const TONE_VALUE_CLASS: Record<KpiTone, string> = {
  neutral: "text-(--color-foreground)",
  danger: "text-(--color-danger-fg)",
  accent: "text-(--color-accent-text)",
  warning: "text-(--color-warning-fg)",
};

interface KpiCardProps {
  title: string;
  description: string;
  icon: LucideIcon;
  tone?: KpiTone;
  /** Main figure; a node so Live value can show one line per currency. */
  children: ReactNode;
  /** When omitted the card is display-only (rendered as a plain region, not a button). */
  onClick?: () => void;
}

const BASE =
  "flex h-full min-w-0 flex-col gap-2 rounded-md border border-(--color-border) bg-(--color-card) px-4 py-3.5 text-left";

/** CC-12 KPI card. Clickable cards open the matching Workspace list. */
export function KpiCard({
  title,
  description,
  icon: Icon,
  tone = "neutral",
  children,
  onClick,
}: KpiCardProps) {
  const body = (
    <>
      <span className="flex min-w-0 items-center gap-1.5 text-sm font-semibold leading-tight text-(--color-foreground)">
        <Icon className="h-4 w-4 shrink-0 opacity-75" aria-hidden="true" />
        <span className="min-w-0 whitespace-normal">{title}</span>
        {onClick && (
          <ChevronRight
            className="ml-auto h-3.5 w-3.5 shrink-0 text-(--color-muted-foreground)"
            aria-hidden="true"
          />
        )}
      </span>
      <span className={`font-bold tabular-nums ${TONE_VALUE_CLASS[tone]}`}>{children}</span>
      <span className="text-xs text-(--color-muted-foreground)">{description}</span>
    </>
  );

  if (!onClick) {
    return <div className={BASE}>{body}</div>;
  }

  return (
    <button
      type="button"
      onClick={onClick}
      className={`${BASE} cursor-pointer transition-colors duration-150 hover:border-(--color-foreground)/40 hover:bg-(--color-surface-subtle) focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring) motion-reduce:transition-none`}
    >
      {body}
    </button>
  );
}

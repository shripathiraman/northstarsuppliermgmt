import { AlertCircle, CheckCircle2, Clock, FileWarning } from "lucide-react";
import type { ExtractionStatus } from "../../api";

interface ExtractionStatusBadgeProps {
  status?: ExtractionStatus;
  error?: string | null;
  compact?: boolean;
}

export function ExtractionStatusBadge({
  status = "PENDING",
  error,
  compact = false,
}: ExtractionStatusBadgeProps) {
  if (status === "EXTRACTED") {
    return (
      <span
        className="inline-flex items-center gap-1 rounded-sm border border-(--color-success-border) bg-(--color-success-bg) px-2 py-0.5 text-[11px] font-semibold text-(--color-success-fg)"
        title="Text extracted — searchable"
      >
        <CheckCircle2 className="h-3 w-3 shrink-0" aria-hidden="true" />
        {compact ? "Searchable" : "Searchable"}
      </span>
    );
  }
  if (status === "NO_TEXT") {
    return (
      <span
        className="inline-flex items-center gap-1 rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) px-2 py-0.5 text-[11px] font-semibold text-(--color-warning-fg)"
        title="Not searchable (no text layer)"
      >
        <FileWarning className="h-3 w-3 shrink-0" aria-hidden="true" />
        {compact ? "No text layer" : "Not searchable – no text layer"}
      </span>
    );
  }
  if (status === "FAILED") {
    return (
      <span
        className="inline-flex items-center gap-1 rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-2 py-0.5 text-[11px] font-semibold text-(--color-danger-fg)"
        title={error || "Text extraction failed"}
      >
        <AlertCircle className="h-3 w-3 shrink-0" aria-hidden="true" />
        Extraction failed
      </span>
    );
  }
  return (
    <span
      className="inline-flex items-center gap-1 rounded-sm border border-(--color-border) bg-(--color-muted) px-2 py-0.5 text-[11px] font-semibold text-(--color-muted-foreground)"
      title="Text extraction pending"
    >
      <Clock className="h-3 w-3 shrink-0" aria-hidden="true" />
      Pending
    </span>
  );
}

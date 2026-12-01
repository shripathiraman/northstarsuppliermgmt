import { AlertTriangle, CheckCircle2, Clock } from "lucide-react";

interface ComplianceStatusChipProps {
  expiryDate: string | null;
}

export function ComplianceStatusChip({ expiryDate }: ComplianceStatusChipProps) {
  if (!expiryDate) {
    return (
      <span className="text-xs text-(--color-muted-foreground)">—</span>
    );
  }

  const today = new Date();
  const todayUtc = Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate());
  const [y, m, d] = expiryDate.split("-").map(Number);
  const expUtc = Date.UTC(y, m - 1, d);
  const days = Math.floor((expUtc - todayUtc) / 86_400_000);

  if (days <= 0) {
    return (
      <span className="inline-flex items-center gap-1 rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-2 py-0.5 text-[11px] font-semibold text-(--color-danger-fg)">
        <AlertTriangle className="h-3 w-3 shrink-0" aria-hidden="true" />
        Expired
      </span>
    );
  }
  if (days <= 60) {
    return (
      <span className="inline-flex items-center gap-1 rounded-sm border border-(--color-warning-border) bg-(--color-warning-bg) px-2 py-0.5 text-[11px] font-semibold text-(--color-warning-fg)">
        <Clock className="h-3 w-3 shrink-0" aria-hidden="true" />
        Expires in {days} {days === 1 ? "day" : "days"}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-sm border border-(--color-success-border) bg-(--color-success-bg) px-2 py-0.5 text-[11px] font-semibold text-(--color-success-fg)">
      <CheckCircle2 className="h-3 w-3 shrink-0" aria-hidden="true" />
      Valid
    </span>
  );
}

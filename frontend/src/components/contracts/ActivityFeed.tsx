import type { ActivityEvent } from "../../api";
import { formatDateTime } from "../../utils/format";

interface ActivityFeedProps {
  events: ActivityEvent[] | undefined;
  isLoading: boolean;
}

export function ActivityFeed({ events, isLoading }: ActivityFeedProps) {
  return (
    <section
      aria-label="Recent activity"
      className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-[var(--radius-md)] border border-[var(--color-border)] bg-[var(--color-card)]"
    >
      <div className="shrink-0 border-b border-[var(--color-border)] px-4 py-3 text-[11px] font-bold tracking-widest text-[var(--color-muted-foreground)] uppercase">
        Recent activity
      </div>
      <div className="flex-1 overflow-y-auto">
        {isLoading ? (
          <div className="space-y-2 p-4">
            <div className="h-9 animate-pulse rounded-[var(--radius-sm)] bg-[var(--color-muted)]" />
            <div className="h-9 animate-pulse rounded-[var(--radius-sm)] bg-[var(--color-muted)]" />
          </div>
        ) : !events || events.length === 0 ? (
          <p className="px-4 py-4 text-xs text-[var(--color-muted-foreground)]">No activity yet</p>
        ) : (
          <ul className="divide-y divide-[var(--color-border)]">
            {events.map((ev) => (
              <li key={ev.id} className="px-4 py-2.5 text-xs">
                <div className="font-medium text-[var(--color-foreground)]">{ev.label}</div>
                <div className="mt-0.5 text-[11px] text-[var(--color-muted-foreground)]">
                  {ev.actor.full_name} · {formatDateTime(ev.occurred_at)}
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}

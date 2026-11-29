import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowUpRight,
  Bell,
  CalendarClock,
  Check,
  CheckCheck,
  Mail,
  Undo2,
  UserCheck,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import {
  fetchNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  withRequestConcurrency,
  type NotificationEventType,
  type NotificationItem,
} from "../../api";
import { isStaleVersionError } from "../../utils/concurrency";
import { formatApiError, formatDateTime } from "../../utils/format";

const POLL_INTERVAL_MS = 60_000;
const LIST_SIZE = 20;

interface EventStyle {
  label: string;
  icon: LucideIcon;
  tone: string;
}

const INFO = "border-(--color-info-border) bg-(--color-info-bg) text-(--color-info-fg)";
const WARNING =
  "border-(--color-warning-border) bg-(--color-warning-bg) text-(--color-warning-fg)";
const DANGER = "border-(--color-danger-border) bg-(--color-danger-bg) text-(--color-danger-fg)";

export const NOTIFICATION_EVENT_STYLES: Record<NotificationEventType, EventStyle> = {
  APPROVAL_ASSIGNED: { label: "Review requested", icon: UserCheck, tone: INFO },
  CONTRACT_RETURNED: { label: "Returned", icon: Undo2, tone: WARNING },
  NOTICE_REMINDER_90: { label: "90-day reminder", icon: CalendarClock, tone: INFO },
  NOTICE_REMINDER_60: { label: "60-day reminder", icon: CalendarClock, tone: INFO },
  NOTICE_REMINDER_30: { label: "30-day reminder", icon: CalendarClock, tone: WARNING },
  ESCALATION: { label: "Escalation", icon: AlertTriangle, tone: DANGER },
  RENEWAL_REVIEW_ASSIGNED: { label: "Renewal review", icon: UserCheck, tone: INFO },
  RENEWAL_REVIEW_RETURNED: { label: "Renewal returned", icon: Undo2, tone: WARNING },
  RENEWAL_REVIEWS_DONE: { label: "Renewal reviews done", icon: Check, tone: INFO },
  RENEWAL_DECIDED: { label: "Renewal decided", icon: CalendarClock, tone: INFO },
  RENEWAL_ESCALATED: { label: "Renewal escalation", icon: AlertTriangle, tone: DANGER },
};

const FALLBACK_EVENT_STYLE: EventStyle = {
  label: "Notification",
  icon: Bell,
  tone: INFO,
};

export function getNotificationEventStyle(eventType: string): EventStyle {
  return (NOTIFICATION_EVENT_STYLES as Record<string, EventStyle>)[eventType] ?? FALLBACK_EVENT_STYLE;
}

interface NotificationBellProps {
  userId: string;
  onOpenContract: (contractId: string, contractRef: string | null) => void;
  onOpenEmailLog?: () => void;
}

export function NotificationBell({
  userId,
  onOpenContract,
  onOpenEmailLog,
}: NotificationBellProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const queryClient = useQueryClient();
  const queryKey = ["notifications", userId];

  const notificationsQuery = useQuery({
    queryKey,
    queryFn: () => fetchNotifications({ size: LIST_SIZE }),
    refetchInterval: POLL_INTERVAL_MS,
  });

  function refresh() {
    return queryClient.invalidateQueries({ queryKey: ["notifications"] });
  }

  const markReadMutation = useMutation({
    mutationFn: (item: NotificationItem) =>
      withRequestConcurrency({ ifMatch: item.version }, () =>
        markNotificationRead(item.id),
      ),
    onMutate: () => setActionError(null),
    onError: (err: unknown) => {
      // A stale version means it was already updated elsewhere: just reload.
      if (!isStaleVersionError(err)) {
        setActionError(formatApiError(err, "Unable to mark the notification as read."));
      }
    },
    onSettled: () => void refresh(),
  });

  const markAllMutation = useMutation({
    mutationFn: markAllNotificationsRead,
    onMutate: () => setActionError(null),
    onError: (err: unknown) =>
      setActionError(formatApiError(err, "Unable to mark notifications as read.")),
    onSettled: () => void refresh(),
  });

  useEffect(() => {
    if (!isOpen) return;
    panelRef.current?.focus();

    function handlePointerDown(event: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setIsOpen(false);
      }
    }
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setIsOpen(false);
        triggerRef.current?.focus();
      }
    }
    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [isOpen]);

  const items = notificationsQuery.data?.items ?? [];
  const unread = notificationsQuery.data?.unread_count ?? 0;
  const badgeText = unread > 9 ? "9+" : String(unread);

  function handleOpenContract(item: NotificationItem) {
    if (!item.contract_id) return;
    setIsOpen(false);
    onOpenContract(item.contract_id, item.contract_ref);
    if (!item.read_at) markReadMutation.mutate(item);
  }

  return (
    <div ref={containerRef} className="relative flex items-center">
      <button
        ref={triggerRef}
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        aria-label={unread > 0 ? `Notifications, ${unread} unread` : "Notifications"}
        aria-expanded={isOpen}
        aria-haspopup="dialog"
        title="Notifications"
        className="relative grid h-9 w-9 cursor-pointer place-items-center rounded-sm border border-(--color-border) bg-(--color-surface-subtle) text-(--color-foreground) transition-colors duration-150 hover:bg-(--color-muted) focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
      >
        <Bell className="h-4.5 w-4.5" aria-hidden="true" />
        {unread > 0 && (
          <span
            aria-hidden="true"
            className="absolute -right-1.5 -top-1.5 grid h-4.5 min-w-4.5 place-items-center rounded-full bg-(--color-destructive) px-1 text-[10px] leading-none font-bold text-(--color-on-destructive)"
          >
            {badgeText}
          </span>
        )}
      </button>

      {isOpen && (
        <div
          ref={panelRef}
          role="dialog"
          aria-label="Notifications"
          tabIndex={-1}
          className="absolute right-0 top-full z-30 mt-2 flex w-88 max-w-[calc(100vw-2rem)] flex-col rounded-md border border-(--color-border) bg-(--color-card) text-(--color-foreground) shadow-lg focus:outline-none"
        >
          <div className="flex items-center justify-between gap-2 border-b border-(--color-border) px-4 py-2.5">
            <h2 className="text-sm font-bold">Notifications</h2>
            <button
              type="button"
              onClick={() => markAllMutation.mutate()}
              disabled={unread === 0 || markAllMutation.isPending}
              title={unread === 0 ? "No unread notifications" : undefined}
              className="inline-flex cursor-pointer items-center gap-1 rounded-sm px-2 py-1 text-xs font-semibold text-(--color-accent-text) transition-colors duration-150 hover:bg-(--color-accent-subtle) focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring) disabled:cursor-not-allowed disabled:text-(--color-muted-foreground) disabled:hover:bg-transparent"
            >
              <CheckCheck className="h-3.5 w-3.5" aria-hidden="true" />
              Mark all as read
            </button>
          </div>

          {actionError && (
            <div
              role="alert"
              className="mx-3 mt-2 rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-3 py-1.5 text-xs font-medium text-(--color-danger-fg)"
            >
              {actionError}
            </div>
          )}

          <div className="max-h-[min(28rem,70vh)] overflow-y-auto">
            {notificationsQuery.isLoading ? (
              <p className="px-4 py-6 text-sm text-(--color-muted-foreground)">
                Loading notifications...
              </p>
            ) : notificationsQuery.isError ? (
              <p className="px-4 py-6 text-sm text-(--color-destructive)">
                Unable to load notifications.
              </p>
            ) : items.length === 0 ? (
              <p className="px-4 py-6 text-sm text-(--color-muted-foreground)">
                You're all caught up.
              </p>
            ) : (
              <ul className="divide-y divide-(--color-border)">
                {items.map((item) => (
                  <NotificationRow
                    key={item.id}
                    item={item}
                    onOpenContract={() => handleOpenContract(item)}
                    onMarkRead={() => markReadMutation.mutate(item)}
                    isMarking={
                      markReadMutation.isPending && markReadMutation.variables?.id === item.id
                    }
                  />
                ))}
              </ul>
            )}
          </div>

          {onOpenEmailLog && (
          <div className="border-t border-(--color-border) px-2 py-1.5">
            <button
              type="button"
              onClick={() => {
                setIsOpen(false);
                onOpenEmailLog();
              }}
              className="flex w-full cursor-pointer items-center gap-2 rounded-sm px-2.5 py-2 text-left text-xs font-medium text-(--color-muted-foreground) transition-colors duration-150 hover:bg-(--color-surface-subtle) hover:text-(--color-foreground) focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
            >
              <Mail className="h-3.5 w-3.5" aria-hidden="true" />
              View email log
            </button>
          </div>
          )}
        </div>
      )}
    </div>
  );
}

interface NotificationRowProps {
  item: NotificationItem;
  onOpenContract: () => void;
  onMarkRead: () => void;
  isMarking: boolean;
}

function NotificationRow({ item, onOpenContract, onMarkRead, isMarking }: NotificationRowProps) {
  const style = getNotificationEventStyle(item.event_type);
  const Icon = style.icon;
  const isUnread = item.read_at === null;

  return (
    <li className={`flex gap-3 px-4 py-3 ${isUnread ? "bg-(--color-accent-subtle)/40" : ""}`}>
      <span
        className={`mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-sm border ${style.tone}`}
        aria-hidden="true"
      >
        <Icon className="h-3.5 w-3.5" />
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex items-start gap-2">
          <p
            className={`min-w-0 flex-1 text-xs leading-snug ${
              isUnread ? "font-bold text-(--color-foreground)" : "font-medium text-(--color-muted-foreground)"
            }`}
          >
            {isUnread && <span className="sr-only">Unread: </span>}
            {item.title}
          </p>
          {isUnread && (
            <button
              type="button"
              onClick={onMarkRead}
              disabled={isMarking}
              aria-label={`Mark ${item.title} as read`}
              title="Mark as read"
              className="-mr-1 -mt-0.5 grid h-6 w-6 shrink-0 cursor-pointer place-items-center rounded-sm text-(--color-muted-foreground) transition-colors duration-150 hover:bg-(--color-surface-subtle) hover:text-(--color-foreground) focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring) disabled:cursor-wait"
            >
              <Check className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          )}
        </div>
        <p className="mt-1 line-clamp-2 text-xs text-(--color-muted-foreground)">{item.body}</p>
        <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-(--color-muted-foreground)">
          <span className="font-semibold">{style.label}</span>
          <time dateTime={item.created_at}>{formatDateTime(item.created_at)}</time>
          {item.contract_id && item.contract_ref && (
            <button
              type="button"
              onClick={onOpenContract}
              aria-label={`Open ${item.contract_ref}`}
              className="inline-flex cursor-pointer items-center gap-0.5 rounded-sm font-semibold text-(--color-accent-text) underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
            >
              {item.contract_ref}
              <ArrowUpRight className="h-3 w-3" aria-hidden="true" />
            </button>
          )}
        </div>
      </div>
    </li>
  );
}

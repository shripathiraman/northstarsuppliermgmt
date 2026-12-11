import { apiFetch } from "./client";
import type { PaginatedResponse } from "./contracts";

export type NotificationEventType =
  | "APPROVAL_ASSIGNED"
  | "CONTRACT_RETURNED"
  | "NOTICE_REMINDER_90"
  | "NOTICE_REMINDER_60"
  | "NOTICE_REMINDER_30"
  | "ESCALATION"
  | "RENEWAL_REVIEW_ASSIGNED"
  | "RENEWAL_REVIEW_RETURNED"
  | "RENEWAL_REVIEWS_DONE"
  | "RENEWAL_DECIDED"
  | "RENEWAL_ESCALATED";

export interface NotificationItem {
  id: string;
  contract_id: string | null;
  contract_ref: string | null;
  contract_title: string | null;
  event_type: NotificationEventType;
  title: string;
  body: string;
  read_at: string | null;
  version: number;
  created_at: string;
}

export interface NotificationList extends PaginatedResponse<NotificationItem> {
  unread_count: number;
}

export interface ReminderRunSummary {
  run_date: string;
  is_monday: boolean;
  milestone_notifications: number;
  escalation_notifications: number;
  emails_logged: number;
  duplicates_skipped: number;
}

export interface EmailLogEntry {
  id: string;
  to_user_id: string;
  to_email: string;
  subject: string;
  body_preview: string;
  contract_id: string | null;
  contract_ref: string | null;
  event_type: NotificationEventType;
  status: "SIMULATED";
  dedupe_key: string;
  created_at: string;
}

export function fetchNotifications(
  params: { unreadOnly?: boolean; page?: number; size?: number } = {},
): Promise<NotificationList> {
  const search = new URLSearchParams();
  if (params.unreadOnly) search.set("unread_only", "true");
  if (params.page !== undefined) search.set("page", String(params.page));
  if (params.size !== undefined) search.set("size", String(params.size));
  const qs = search.toString();
  return apiFetch<NotificationList>(`/notifications${qs ? `?${qs}` : ""}`);
}

/** Mark one notification read. Callers wrap this in withRequestConcurrency({ ifMatch: version }). */
export function markNotificationRead(
  notificationId: string,
): Promise<NotificationItem> {
  return apiFetch<NotificationItem>(`/notifications/${notificationId}/read`, {
    method: "POST",
  });
}

export function markAllNotificationsRead(): Promise<{ updated: number }> {
  return apiFetch<{ updated: number }>("/notifications/read-all", {
    method: "POST",
  });
}

export function runReminders(): Promise<ReminderRunSummary> {
  return apiFetch<ReminderRunSummary>("/notifications/run-reminders", {
    method: "POST",
  });
}

export function fetchEmailLog(
  params: { page?: number; size?: number } = {},
): Promise<PaginatedResponse<EmailLogEntry>> {
  const search = new URLSearchParams();
  if (params.page !== undefined) search.set("page", String(params.page));
  if (params.size !== undefined) search.set("size", String(params.size));
  const qs = search.toString();
  return apiFetch<PaginatedResponse<EmailLogEntry>>(
    `/email-log${qs ? `?${qs}` : ""}`,
  );
}

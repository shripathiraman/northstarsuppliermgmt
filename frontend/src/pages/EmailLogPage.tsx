import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { BellRing, Mail } from "lucide-react";
import { useState } from "react";
import { fetchEmailLog, runReminders, type ReminderRunSummary } from "../api";
import { PaginationBar } from "../components/common/PaginationBar";
import { getNotificationEventStyle } from "../components/layout/NotificationBell";
import { formatApiError, formatDateTime } from "../utils/format";

interface EmailLogPageProps {
  isAdmin: boolean;
  /** PROCUREMENT and ADMIN may trigger the reminder runner (hidden for other roles). */
  canRunReminders: boolean;
  onOpenContract?: (contractId: string) => void;
}

function plural(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}

function describeRun(summary: ReminderRunSummary): string {
  return (
    `Reminders run for ${summary.run_date}: ` +
    `${plural(summary.milestone_notifications, "reminder")}, ` +
    `${plural(summary.escalation_notifications, "escalation")}, ` +
    `${summary.emails_logged} emails logged, ${summary.duplicates_skipped} already sent.`
  );
}

export function EmailLogPage({
  isAdmin,
  canRunReminders,
  onOpenContract,
}: EmailLogPageProps) {
  const queryClient = useQueryClient();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);
  const [runMessage, setRunMessage] = useState<string | null>(null);
  const [runError, setRunError] = useState<string | null>(null);

  const emailQuery = useQuery({
    queryKey: ["email-log", page, pageSize],
    queryFn: () => fetchEmailLog({ page, size: pageSize }),
    placeholderData: keepPreviousData,
  });

  const runMutation = useMutation({
    mutationFn: runReminders,
    onMutate: () => {
      setRunMessage(null);
      setRunError(null);
    },
    onSuccess: (summary) => {
      setRunMessage(describeRun(summary));
      void Promise.all([
        queryClient.invalidateQueries({ queryKey: ["email-log"] }),
        queryClient.invalidateQueries({ queryKey: ["notifications"] }),
      ]);
    },
    onError: (err: unknown) => setRunError(formatApiError(err, "Unable to run reminders.")),
  });

  const items = emailQuery.data?.items ?? [];
  const total = emailQuery.data?.total ?? 0;

  return (
    <div className="flex min-h-0 flex-1 flex-col p-4 sm:p-6">
      <div className="mx-auto flex min-h-0 w-full max-w-7xl flex-1 flex-col rounded-md border border-(--color-border) bg-(--color-card)">
        <div className="flex flex-wrap items-center gap-3 border-b border-(--color-border) px-5 py-4">
          <div className="flex items-center gap-2.5">
            <Mail className="h-5 w-5 text-(--color-primary)" aria-hidden="true" />
            <div>
              <h1 className="text-lg font-bold tracking-tight text-(--color-foreground)">
                Simulated Email Log
              </h1>
              <p className="text-xs text-(--color-muted-foreground)">
                {isAdmin
                  ? "All simulated emails visible to you. No real email is sent."
                  : "Simulated emails addressed to you. No real email is sent."}
              </p>
            </div>
          </div>

          {canRunReminders && (
            <div className="ml-auto">
              <button
                type="button"
                onClick={() => runMutation.mutate()}
                disabled={runMutation.isPending}
                className="inline-flex h-8.5 cursor-pointer items-center gap-1.5 rounded-sm bg-(--color-primary) px-3.5 text-xs font-semibold text-(--color-on-primary) transition-opacity duration-150 hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring) disabled:cursor-wait disabled:opacity-60"
              >
                <BellRing className="h-3.5 w-3.5" aria-hidden="true" />
                {runMutation.isPending ? "Running..." : "Run reminders"}
              </button>
            </div>
          )}
        </div>

        {runMessage && (
          <div
            role="status"
            className="mx-5 mt-3 rounded-sm border border-(--color-success-border) bg-(--color-success-bg) px-3.5 py-2 text-xs font-medium text-(--color-success-fg)"
          >
            {runMessage}
          </div>
        )}
        {runError && (
          <div
            role="alert"
            className="mx-5 mt-3 rounded-sm border border-(--color-danger-border) bg-(--color-danger-bg) px-3.5 py-2 text-xs font-medium text-(--color-danger-fg)"
          >
            {runError}
          </div>
        )}

        <div className="flex-1 overflow-auto" aria-busy={emailQuery.isFetching}>
          {emailQuery.isLoading ? (
            <p className="p-6 text-sm text-(--color-muted-foreground)">Loading email log...</p>
          ) : emailQuery.isError ? (
            <div className="p-6 text-sm text-(--color-destructive)">
              Unable to load the email log.
            </div>
          ) : items.length === 0 ? (
            <p className="p-6 text-sm text-(--color-muted-foreground)">No simulated emails yet.</p>
          ) : (
            <table
              className={`w-full min-w-240 border-collapse text-left text-xs transition-opacity ${
                emailQuery.isPlaceholderData ? "opacity-60" : ""
              }`}
            >
              <caption className="sr-only">Simulated outbound emails, newest first</caption>
              <thead className="sticky top-0 bg-(--color-surface-subtle) text-[11px] font-bold uppercase tracking-widest text-(--color-muted-foreground)">
                <tr className="border-b border-(--color-border)">
                  <th scope="col" className="px-4 py-3">Sent</th>
                  <th scope="col" className="px-4 py-3">To</th>
                  <th scope="col" className="px-4 py-3">Subject</th>
                  <th scope="col" className="px-4 py-3">Contract</th>
                  <th scope="col" className="px-4 py-3">Event</th>
                  <th scope="col" className="px-4 py-3">Status</th>
                  <th scope="col" className="px-4 py-3">Dedupe key</th>
                  <th scope="col" className="px-4 py-3">ID</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-(--color-border)">
                {items.map((e) => (
                  <tr key={e.id} className="align-top hover:bg-(--color-surface-subtle)">
                    <td className="whitespace-nowrap px-4 py-3 text-(--color-muted-foreground)">
                      <time dateTime={e.created_at}>{formatDateTime(e.created_at)}</time>
                    </td>
                    <td className="px-4 py-3 text-(--color-foreground)" title={`User ID ${e.to_user_id}`}>
                      {e.to_email}
                    </td>
                    <td className="max-w-md px-4 py-3">
                      <div className="font-semibold text-(--color-foreground)">{e.subject}</div>
                      <div className="mt-0.5 line-clamp-2 text-(--color-muted-foreground)">
                        {e.body_preview}
                      </div>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-(--color-foreground)">
                      {e.contract_id && onOpenContract ? (
                        <button
                          type="button"
                          onClick={() => {
                            if (e.contract_id) onOpenContract(e.contract_id);
                          }}
                          className="cursor-pointer font-mono font-semibold text-(--color-accent-text) hover:underline focus-visible:outline-2 focus-visible:outline-(--color-ring)"
                        >
                          {e.contract_ref ?? e.contract_id}
                        </button>
                      ) : (
                        e.contract_ref ?? "–"
                      )}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">
                      {(() => {
                        const style = getNotificationEventStyle(e.event_type);
                        return (
                          <span
                            className={`inline-flex rounded-sm border px-2 py-0.5 text-[11px] font-medium ${style.tone}`}
                          >
                            {style.label}
                          </span>
                        );
                      })()}
                    </td>
                    <td className="px-4 py-3">
                      <span className="inline-flex rounded-sm border border-(--color-border) bg-(--color-surface-subtle) px-2 py-0.5 text-[11px] font-semibold text-(--color-muted-foreground)">
                        {e.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] break-all text-(--color-muted-foreground)">
                      {e.dedupe_key}
                    </td>
                    <td
                      className="whitespace-nowrap px-4 py-3 font-mono text-[11px] text-(--color-muted-foreground)"
                      title={e.id}
                    >
                      {e.id.slice(0, 8)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        {total > 0 && (
          <PaginationBar
            page={page}
            pageSize={pageSize}
            total={total}
            itemLabel="emails"
            isFetching={emailQuery.isFetching}
            onPageChange={setPage}
            onPageSizeChange={(size) => {
              setPageSize(size);
              setPage(1);
            }}
          />
        )}
      </div>
    </div>
  );
}

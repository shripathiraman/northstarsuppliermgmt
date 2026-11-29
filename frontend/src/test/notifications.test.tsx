import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../api";
import { NotificationBell } from "../components/layout/NotificationBell";
import { EmailLogPage } from "../pages/EmailLogPage";
import { WorkspacePage } from "../pages/WorkspacePage";

function getHeader(init: RequestInit | undefined, name: string): string | null {
  if (!init?.headers) return null;
  return new Headers(init.headers).get(name);
}

function mockMarkReadResponse() {
  return vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(
      JSON.stringify({ ...UNREAD_RETURNED, read_at: "2026-11-28T11:00:00Z", version: 2 }),
      { status: 200, headers: { "Content-Type": "application/json", ETag: '"2"' } },
    ),
  );
}

const UNREAD_RETURNED: api.NotificationItem = {
  id: "n1",
  contract_id: "c2",
  contract_ref: "NS-2026-0002",
  contract_title: "Orbit Logistics – Courier SLA",
  event_type: "CONTRACT_RETURNED",
  title: "Returned: NS-2026-0002",
  body: "Daniel Weber (Legal) returned NS-2026-0002.",
  read_at: null,
  version: 1,
  created_at: "2026-11-28T09:00:00Z",
};

const READ_REMINDER: api.NotificationItem = {
  id: "n2",
  contract_id: "c1",
  contract_ref: "NS-2026-0001",
  contract_title: "Apex IT Services – Support Renewal",
  event_type: "NOTICE_REMINDER_90",
  title: "Notice deadline in 63 days: NS-2026-0001",
  body: "NS-2026-0001 reaches its notice deadline on 2027-01-30.",
  read_at: "2026-11-28T10:00:00Z",
  version: 2,
  created_at: "2026-11-27T09:00:00Z",
};

function listOf(
  items: api.NotificationItem[],
  unread = items.filter((i) => !i.read_at).length,
): api.NotificationList {
  return { items, page: 1, size: 20, total: items.length, unread_count: unread };
}

function renderBell(props: Partial<React.ComponentProps<typeof NotificationBell>> = {}) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const onOpenContract = vi.fn();
  const onOpenEmailLog = vi.fn();
  render(
    <QueryClientProvider client={qc}>
      <NotificationBell
        userId="u1"
        onOpenContract={onOpenContract}
        onOpenEmailLog={onOpenEmailLog}
        {...props}
      />
    </QueryClientProvider>,
  );
  return { onOpenContract, onOpenEmailLog };
}

describe("Notification bell (US-12)", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("AC-12.7 shows the unread count badge on the header bell", async () => {
    vi.spyOn(api, "fetchNotifications").mockResolvedValue(
      listOf([UNREAD_RETURNED, READ_REMINDER]),
    );
    renderBell();

    const bell = await screen.findByRole("button", {
      name: "Notifications, 1 unread",
    });
    expect(within(bell).getByText("1")).toBeInTheDocument();
  });

  it("AC-12.7 shows no badge when everything is read", async () => {
    vi.spyOn(api, "fetchNotifications").mockResolvedValue(listOf([READ_REMINDER]));
    renderBell();

    const bell = await screen.findByRole("button", { name: "Notifications" });
    expect(within(bell).queryByText(/\d/)).not.toBeInTheDocument();
  });

  it("AC-12.7 opens the list and closes it with Escape", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "fetchNotifications").mockResolvedValue(
      listOf([UNREAD_RETURNED, READ_REMINDER]),
    );
    renderBell();

    const bell = await screen.findByRole("button", { name: /Notifications/ });
    await user.click(bell);
    const panel = screen.getByRole("dialog", { name: "Notifications" });
    expect(within(panel).getByText("Returned: NS-2026-0002")).toBeInTheDocument();
    expect(
      within(panel).getByText("Notice deadline in 63 days: NS-2026-0001"),
    ).toBeInTheDocument();

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog", { name: "Notifications" })).not.toBeInTheDocument();
    expect(bell).toHaveFocus();
  });

  it("renders renewal notification event types without crashing", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "fetchNotifications").mockResolvedValue(
      listOf([
        {
          ...UNREAD_RETURNED,
          id: "n-renewal-1",
          event_type: "RENEWAL_REVIEW_ASSIGNED",
          title: "Renewal review requested: NS-2026-0008",
        },
        {
          ...READ_REMINDER,
          id: "n-renewal-2",
          event_type: "RENEWAL_DECIDED",
          title: "Renewal decided: NS-2026-0008",
        },
      ]),
    );
    renderBell();

    const bell = await screen.findByRole("button", { name: /Notifications/ });
    await user.click(bell);
    const panel = screen.getByRole("dialog", { name: "Notifications" });
    expect(within(panel).getByText("Renewal review requested: NS-2026-0008")).toBeInTheDocument();
    expect(within(panel).getByText("Renewal decided: NS-2026-0008")).toBeInTheDocument();
  });

  it("AC-12.7 one-click contract link opens the contract and marks it read", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "fetchNotifications").mockResolvedValue(listOf([UNREAD_RETURNED]));
    const fetchSpy = mockMarkReadResponse();
    const { onOpenContract } = renderBell();

    await user.click(await screen.findByRole("button", { name: /Notifications/ }));
    await user.click(screen.getByRole("button", { name: "Open NS-2026-0002" }));

    expect(onOpenContract).toHaveBeenCalledWith("c2", "NS-2026-0002");
    await waitFor(() => expect(fetchSpy).toHaveBeenCalledTimes(1));
    expect(String(fetchSpy.mock.calls[0][0])).toBe("/api/v1/notifications/n1/read");
    expect(getHeader(fetchSpy.mock.calls[0][1], "If-Match")).toBe('"1"');
  });

  it("AC-12.7 Mark as read sends If-Match with the notification version and refreshes", async () => {
    const user = userEvent.setup();
    const listSpy = vi
      .spyOn(api, "fetchNotifications")
      .mockResolvedValueOnce(listOf([UNREAD_RETURNED]))
      .mockResolvedValue(
        listOf([{ ...UNREAD_RETURNED, read_at: "2026-11-28T11:00:00Z", version: 2 }]),
      );
    const fetchSpy = mockMarkReadResponse();
    renderBell();

    await user.click(await screen.findByRole("button", { name: /Notifications/ }));
    await user.click(
      screen.getByRole("button", { name: "Mark Returned: NS-2026-0002 as read" }),
    );

    await waitFor(() => expect(fetchSpy).toHaveBeenCalledTimes(1));
    expect(fetchSpy.mock.calls[0][1]?.method).toBe("POST");
    expect(getHeader(fetchSpy.mock.calls[0][1], "If-Match")).toBe('"1"');
    await waitFor(() => expect(listSpy).toHaveBeenCalledTimes(2));
    expect(
      await screen.findByRole("button", { name: "Notifications" }),
    ).toBeInTheDocument();
  });

  it("AC-12.7 Mark all as read is disabled with nothing unread and calls read-all otherwise", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "fetchNotifications").mockResolvedValue(listOf([UNREAD_RETURNED]));
    const readAll = vi.spyOn(api, "markAllNotificationsRead").mockResolvedValue({ updated: 1 });
    renderBell();

    await user.click(await screen.findByRole("button", { name: /Notifications/ }));
    const markAll = screen.getByRole("button", { name: "Mark all as read" });
    expect(markAll).toBeEnabled();
    await user.click(markAll);
    await waitFor(() => expect(readAll).toHaveBeenCalledTimes(1));
  });

  it("AC-12.7 header bell link filters the workspace to the contract and selects it", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "fetchNotifications").mockResolvedValue(listOf([UNREAD_RETURNED]));
    vi.spyOn(api, "markNotificationRead").mockResolvedValue({
      ...UNREAD_RETURNED,
      read_at: "2026-11-28T11:00:00Z",
      version: 2,
    });
    vi.spyOn(api, "fetchWorkspaceSummary").mockResolvedValue({
      as_of: "2026-11-28",
      due_soon: 0,
      awaiting_me: 0,
      at_risk: 1,
    });
    const contractsSpy = vi
      .spyOn(api, "fetchContracts")
      .mockResolvedValue({ items: [], page: 1, size: 25, total: 0 });
    const detailSpy = vi
      .spyOn(api, "fetchContractDetail")
      .mockRejectedValue(new api.ApiError(404, "CONTRACT_NOT_FOUND", "Contract not found."));
    vi.spyOn(api, "fetchContractActivity").mockResolvedValue([]);

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <WorkspacePage
          user={{
            id: "u6",
            full_name: "Tom Becker",
            email: "tom.becker@northstar.test",
            role: "BUSINESS_OWNER",
            department: null,
          }}
          onSignOut={vi.fn()}
        />
      </QueryClientProvider>,
    );

    await user.click(await screen.findByRole("button", { name: "Notifications, 1 unread" }));
    await user.click(screen.getByRole("button", { name: "Open NS-2026-0002" }));

    await waitFor(() =>
      expect(contractsSpy).toHaveBeenCalledWith(
        expect.objectContaining({ q: "NS-2026-0002", bucket: null, page: 1 }),
      ),
    );
    expect(screen.getByRole("searchbox")).toHaveValue("NS-2026-0002");
    expect(detailSpy).toHaveBeenCalledWith("c2");
  });

  it("AC-12.7 shows an empty state and links to the email log", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "fetchNotifications").mockResolvedValue(listOf([]));
    const { onOpenEmailLog } = renderBell();

    await user.click(await screen.findByRole("button", { name: "Notifications" }));
    expect(screen.getByText("You're all caught up.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Mark all as read" })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "View email log" }));
    expect(onOpenEmailLog).toHaveBeenCalled();
  });
});

const EMAIL_ROW: api.EmailLogEntry = {
  id: "e1a2b3c4-0000-0000-0000-000000000001",
  to_user_id: "u6",
  to_email: "tom.becker@northstar.test",
  subject: "[Northstar] Notice deadline in 19 days: NS-2026-0002",
  body_preview: "NS-2026-0002 reaches its notice deadline on 2026-12-17 (30-day reminder).",
  contract_id: "c2",
  contract_ref: "NS-2026-0002",
  event_type: "NOTICE_REMINDER_30",
  status: "SIMULATED",
  dedupe_key: "NOTICE_REMINDER_30:c2:2026-12-17",
  created_at: "2026-11-28T09:00:00Z",
};

function renderEmailLog(props: React.ComponentProps<typeof EmailLogPage>) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <EmailLogPage {...props} />
    </QueryClientProvider>,
  );
}

describe("Simulated Email Log page (US-12)", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("AC-12.8 renders the caller's own simulated emails for a non-admin", async () => {
    const spy = vi
      .spyOn(api, "fetchEmailLog")
      .mockResolvedValue({ items: [EMAIL_ROW], page: 1, size: 25, total: 1 });
    renderEmailLog({ isAdmin: false, canRunReminders: false });

    expect(
      await screen.findByRole("heading", { name: "Simulated Email Log" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Simulated emails addressed to you. No real email is sent.")).toBeInTheDocument();
    const row = (await screen.findByText(EMAIL_ROW.subject)).closest("tr");
    expect(row).not.toBeNull();
    const cells = within(row as HTMLElement);
    expect(cells.getByText("tom.becker@northstar.test")).toBeInTheDocument();
    expect(cells.getByText("NS-2026-0002")).toBeInTheDocument();
    expect(cells.getByText("30-day reminder")).toBeInTheDocument();
    expect(cells.getByText("SIMULATED")).toBeInTheDocument();
    expect(cells.getByText(EMAIL_ROW.dedupe_key)).toBeInTheDocument();
    expect(spy).toHaveBeenCalledWith({ page: 1, size: 25 });
    expect(screen.queryByRole("button", { name: "Run reminders" })).not.toBeInTheDocument();
  });

  it("AC-12.8 admin sees all emails and can run reminders", async () => {
    const user = userEvent.setup();
    const listSpy = vi
      .spyOn(api, "fetchEmailLog")
      .mockResolvedValue({ items: [EMAIL_ROW], page: 1, size: 25, total: 1 });
    const runSpy = vi.spyOn(api, "runReminders").mockResolvedValue({
      run_date: "2026-11-30",
      is_monday: true,
      milestone_notifications: 3,
      escalation_notifications: 2,
      emails_logged: 5,
      duplicates_skipped: 1,
    });
    renderEmailLog({ isAdmin: true, canRunReminders: true });

    expect(
      await screen.findByText("All simulated emails visible to you. No real email is sent."),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Run reminders" }));

    await waitFor(() => expect(runSpy).toHaveBeenCalledTimes(1));
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Reminders run for 2026-11-30: 3 reminders, 2 escalations, 5 emails logged, 1 already sent.",
    );
    await waitFor(() => expect(listSpy).toHaveBeenCalledTimes(2));
  });

  it("AC-12.8 shows an empty state", async () => {
    vi.spyOn(api, "fetchEmailLog").mockResolvedValue({ items: [], page: 1, size: 25, total: 0 });
    renderEmailLog({ isAdmin: false, canRunReminders: false });
    expect(await screen.findByText("No simulated emails yet.")).toBeInTheDocument();
  });

  it("AC-12.8 the sidebar Email log entry opens the page for every role", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "fetchNotifications").mockResolvedValue(listOf([]));
    vi.spyOn(api, "fetchWorkspaceSummary").mockResolvedValue({
      as_of: "2026-11-28",
      due_soon: 0,
      awaiting_me: 0,
      at_risk: 0,
    });
    vi.spyOn(api, "fetchContracts").mockResolvedValue({ items: [], page: 1, size: 25, total: 0 });
    vi.spyOn(api, "fetchEmailLog").mockResolvedValue({ items: [], page: 1, size: 25, total: 0 });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <WorkspacePage
          user={{
            id: "u4",
            full_name: "Lucas Klein",
            email: "lucas.klein@northstar.test",
            role: "SECURITY",
            department: null,
          }}
          onSignOut={vi.fn()}
        />
      </QueryClientProvider>,
    );

    await user.click(await screen.findByRole("button", { name: "Email log" }));
    expect(
      await screen.findByRole("heading", { name: "Simulated Email Log" }),
    ).toBeInTheDocument();
    expect(window.location.pathname).toBe("/email-log");
  });
});

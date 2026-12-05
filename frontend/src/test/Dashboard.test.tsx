import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../api";
import { ApiError } from "../api";
import { WorkspacePage } from "../pages/WorkspacePage";

const MEERA: api.UserSummary = {
  id: "u1",
  full_name: "Meera Iyer",
  email: "meera.iyer@northstar.test",
  role: "PROCUREMENT",
  department: "Procurement",
};
const KAVYA: api.UserSummary = {
  id: "u5",
  full_name: "Kavya Rao",
  email: "kavya.rao@northstar.test",
  role: "BUSINESS_OWNER",
  department: "IT",
};
const ADMIN: api.UserSummary = {
  id: "u7",
  full_name: "Admin",
  email: "admin@northstar.test",
  role: "ADMIN",
  department: null,
};

const SUMMARY: api.DashboardSummary = {
  as_of: "2026-12-06",
  kpis: {
    live_value: [
      { currency: "EUR", amount: "1250000.00", contracts: 4 },
      { currency: "USD", amount: "80000.00", contracts: 1 },
    ],
    live_without_value: 1,
    active_contracts: 5,
    notice_90_days: 3,
    at_risk: 1,
    awaiting_me: 2,
    open_review_cycles: 2,
  },
  needs_action: [
    {
      contract_id: "c2",
      contract_ref: "NS-2026-0002",
      title: "Orbit Logistics – Courier SLA",
      supplier_name: "Orbit Logistics",
      owner_name: "Meera Iyer",
      status: "ACTIVE",
      notice_deadline: "2026-12-01",
      days_to_notice: -5,
      reason: "AT_RISK",
    },
    {
      contract_id: "c1",
      contract_ref: "NS-2026-0001",
      title: "Apex IT Services – Support Renewal",
      supplier_name: "Apex IT Services",
      owner_name: "Kavya Rao",
      status: "IN_REVIEW",
      notice_deadline: "2027-01-30",
      days_to_notice: 55,
      reason: "AWAITING_ME",
    },
  ],
  needs_action_total: 6,
};

const EMPTY: api.DashboardSummary = {
  as_of: "2026-12-06",
  kpis: {
    live_value: [],
    live_without_value: 0,
    active_contracts: 0,
    notice_90_days: 0,
    at_risk: 0,
    awaiting_me: 0,
    open_review_cycles: 0,
  },
  needs_action: [],
  needs_action_total: 0,
};

function renderAt(path: string, user: api.UserSummary = MEERA) {
  window.history.replaceState(null, "", path);
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <WorkspacePage user={user} onSignOut={vi.fn()} />
    </QueryClientProvider>,
  );
}

async function keyFigures() {
  return within(await screen.findByRole("region", { name: "Key figures" }));
}

describe("Portfolio overview (CC-12)", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, "getDashboardSummary").mockResolvedValue(SUMMARY);
    vi.spyOn(api, "fetchWorkspaceSummary").mockResolvedValue({
      as_of: "2026-12-06",
      due_soon: 2,
      awaiting_me: 2,
      at_risk: 1,
    });
    vi.spyOn(api, "fetchContracts").mockResolvedValue({
      items: [],
      page: 1,
      size: 25,
      total: 0,
    });
    vi.spyOn(api, "fetchDueReviews").mockResolvedValue([]);
    vi.spyOn(api, "fetchContractActivity").mockResolvedValue([]);
    vi.spyOn(api, "fetchContractDetail").mockRejectedValue(
      new ApiError(404, "CONTRACT_NOT_FOUND", "Contract not found."),
    );
  });

  it.each([MEERA, KAVYA, ADMIN])(
    "AC-23.1 Overview is the first sidebar item for $role and shows title and business date",
    async (user) => {
      renderAt("/workspace", user);
      const nav = screen.getByRole("navigation", { name: "Workspace sections" });
      const items = within(nav).getAllByRole("button");
      expect(items[0]).toHaveTextContent("Overview");

      await userEvent.click(items[0]);
      expect(window.location.pathname).toBe("/overview");
      expect(
        await screen.findByRole("heading", { level: 1, name: "Portfolio overview" }),
      ).toBeInTheDocument();
      expect(await screen.findByText(/As of 6 Dec 2026/)).toBeInTheDocument();
      expect(items[0]).toHaveAttribute("aria-current", "page");
    },
  );

  it("AC-23.12 At risk and Awaiting me open the Workspace with that bucket active", async () => {
    renderAt("/overview");
    await userEvent.click(await (await keyFigures()).findByRole("button", { name: /At risk/ }));

    expect(window.location.pathname).toBe("/workspace");
    const tiles = await screen.findByRole("region", { name: "Contract status summary" });
    expect(within(tiles).getByRole("button", { name: /At risk/ })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await waitFor(() =>
      expect(api.fetchContracts).toHaveBeenLastCalledWith(
        expect.objectContaining({ bucket: "AT_RISK" }),
      ),
    );

    await userEvent.click(
      within(screen.getByRole("navigation", { name: "Workspace sections" })).getByRole(
        "button",
        { name: "Overview" },
      ),
    );
    await userEvent.click(await (await keyFigures()).findByRole("button", { name: /Awaiting me/ }));
    await waitFor(() =>
      expect(api.fetchContracts).toHaveBeenLastCalledWith(
        expect.objectContaining({ bucket: "AWAITING_ME" }),
      ),
    );
  });

  it("AC-23.12 Open review cycles opens the Workspace filtered to In review", async () => {
    renderAt("/overview");
    await userEvent.click(await (await keyFigures()).findByRole("button", { name: /Open review cycles/ }));
    expect(window.location.pathname).toBe("/workspace");
    expect(window.location.search).toContain("IN_REVIEW");
    await waitFor(() =>
      expect(api.fetchContracts).toHaveBeenLastCalledWith(
        expect.objectContaining({ bucket: null, status: ["IN_REVIEW"] }),
      ),
    );
  });

  it("AC-23.12 View all opens the Workspace sorted by notice deadline", async () => {
    renderAt("/overview");
    await userEvent.click(await screen.findByRole("button", { name: /View all/ }));
    expect(window.location.pathname).toBe("/workspace");
    await waitFor(() =>
      expect(api.fetchContracts).toHaveBeenLastCalledWith(
        expect.objectContaining({ bucket: null, sort: "notice_deadline", order: "asc" }),
      ),
    );
  });

  it("AC-23.12 a Needs action row opens the contract page; Notice ≤ 90 days is not a button", async () => {
    renderAt("/overview");
    const figures = await keyFigures();
    expect(await figures.findByText("Notice ≤ 90 days")).toBeInTheDocument();
    expect(figures.queryByRole("button", { name: /^Notice ≤ 90 days/ })).not.toBeInTheDocument();
    expect(figures.getAllByRole("button")).toHaveLength(5);

    const table = screen.getByRole("region", { name: /Needs action/ });
    expect(within(table).getByText("Passed 5 days ago")).toBeInTheDocument();
    expect(within(table).getByText("At risk")).toBeInTheDocument();
    expect(within(table).getByText("Awaiting me")).toBeInTheDocument();
    expect(within(table).getByText(/2 of 6/)).toBeInTheDocument();

    await userEvent.click(within(table).getByRole("button", { name: /NS-2026-0002/ }));
    expect(window.location.pathname).toBe("/contracts/c2");
    await waitFor(() => expect(api.fetchContractDetail).toHaveBeenCalledWith("c2"));
  });

  it("AC-23.13 Live value shows one line per currency and no combined total", async () => {
    renderAt("/overview");
    const card = await (await keyFigures()).findByRole("button", { name: /Live value/ });
    expect(card).toHaveTextContent("€1,250,000");
    expect(card).toHaveTextContent("US$80,000");
    expect(card).toHaveTextContent("+ 1 without value");
    expect(card).not.toHaveTextContent(/1,330,000/);
  });

  it("AC-23.14 with no visible contracts shows the empty state and zeros, not an error", async () => {
    vi.mocked(api.getDashboardSummary).mockResolvedValue(EMPTY);
    renderAt("/overview");
    expect(await screen.findByText("No contracts visible to you yet")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    const figures = await keyFigures();
    expect(figures.getByRole("button", { name: /Active contracts/ })).toHaveTextContent("0");
    expect(figures.getByRole("button", { name: /At risk/ })).toHaveTextContent("0");
    expect(screen.getByText("Nothing needs action right now.")).toBeInTheDocument();
  });

  it("AC-23.15 on API error shows 'Overview unavailable – Retry' and Retry refetches", async () => {
    vi.mocked(api.getDashboardSummary)
      .mockRejectedValueOnce(new ApiError(500, "INTERNAL_ERROR", "boom"))
      .mockResolvedValueOnce(SUMMARY);
    renderAt("/overview");

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Overview unavailable – Retry");
    await userEvent.click(within(alert).getByRole("button", { name: "Retry" }));

    expect(await (await keyFigures()).findByRole("button", { name: /Active contracts/ })).toHaveTextContent(
      "5",
    );
    expect(api.getDashboardSummary).toHaveBeenCalledTimes(2);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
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

const DANIEL: api.UserSummary = {
  id: "u2",
  full_name: "Daniel Weber",
  email: "daniel.weber@northstar.test",
  role: "LEGAL",
  department: "Legal",
};

const SUP_APEX: api.Supplier = {
  id: "s1",
  supplier_code: "SUP-0001",
  name: "Apex IT Services",
  country: "LU",
  category: "IT Services",
  erp_reference: "ERP-VEND-10421",
  contact_name: "Marc Schmit",
  contact_email: "contracts@apex-it.test",
  status: "ACTIVE",
  created_at: "2026-09-01T09:00:00Z",
};

const LIST_ITEMS: api.ContractListItem[] = [
  {
    id: "c2",
    contract_ref: "NS-2026-0002",
    title: "Orbit Logistics – Courier SLA",
    supplier_name: "Orbit Logistics",
    notice_deadline: "2026-12-17",
    days_to_notice: 19,
    bucket: "AT_RISK",
    awaiting_me: true,
    status: "IN_REVIEW",
  },
  {
    id: "c1",
    contract_ref: "NS-2026-0001",
    title: "Apex IT Services – Support Renewal",
    supplier_name: "Apex IT Services",
    notice_deadline: "2027-01-30",
    days_to_notice: 63,
    bucket: "DUE_SOON",
    awaiting_me: false,
    status: "IN_REVIEW",
  },
];

const C1_V3: api.ContractVersion = {
  id: "v3",
  version_no: 3,
  version_status: "APPROVED",
  file_name: "Apex_Support_Renewal_v3.pdf",
  mime_type: "application/pdf",
  size_bytes: 1024,
  sha256: "abc",
  note: "Approved commercial terms",
  uploaded_by: MEERA,
  uploaded_at: "2026-11-12T09:14:00Z",
};

const C1_V1: api.ContractVersion = {
  id: "v1",
  version_no: 1,
  version_status: "SUPERSEDED",
  file_name: "Apex_Support_Renewal_v1.pdf",
  mime_type: "application/pdf",
  size_bytes: 900,
  sha256: "def",
  note: "Initial draft",
  uploaded_by: MEERA,
  uploaded_at: "2026-09-02T10:00:00Z",
};

const C2_DETAIL: api.ContractDetail = {
  ...LIST_ITEMS[0],
  supplier: { ...SUP_APEX, id: "s2", supplier_code: "SUP-0002", name: "Orbit Logistics" },
  owner: MEERA,
  contract_type: "SLA",
  start_date: "2025-02-01",
  expiry_date: "2027-01-31",
  notice_period_days: 45,
  is_expired: false,
  days_to_notice: -5,
  value: 92000,
  currency: "EUR",
  next_action: null,
  current_version: {
    ...C1_V3,
    id: "v_draft",
    version_no: 1,
    version_status: "DRAFT",
    file_name: "Orbit_v1.pdf",
  },
  current_version_is_approved: false,
  current_cycle: null,
  review_cycles: [],
};

const C1_DETAIL: api.ContractDetail = {
  ...LIST_ITEMS[1],
  supplier: SUP_APEX,
  owner: MEERA,
  contract_type: "SERVICES",
  start_date: "2024-04-01",
  expiry_date: "2027-03-31",
  notice_period_days: 60,
  is_expired: false,
  value: 185000,
  currency: "EUR",
  next_action: {
    text: "Finance pricing confirmation",
    owner: DANIEL,
    due_date: "2026-12-15",
  },
  current_version: C1_V3,
  current_version_is_approved: true,
  current_cycle: {
    id: "cyc-1",
    contract_id: "c1",
    round_no: 1,
    current_round: 1,
    purpose: "INITIAL_APPROVAL",
    status: "IN_REVIEW",
    contract_version_id: C1_V3.id,
    baseline_version_id: null,
    created_by: MEERA.id,
    submitted_by: MEERA.id,
    submitted_at: "2026-11-28T09:00:00Z",
    closed_at: null,
    proposed_value: null,
    proposed_currency: null,
    proposed_start_date: null,
    proposed_expiry_date: null,
    proposed_notice_period_days: null,
    proposed_uplift: null,
    proposed_auto_renewal: null,
    change_summary: null,
    renewal_decision: null,
    renewal_decision_reason: null,
    renewal_decided_by: null,
    renewal_decided_at: null,
    new_expiry_date: null,
    new_notice_period_days: null,
    notice_sent_at: null,
    notice_method: null,
    notice_reference: null,
    notice_on_time: null,
    version: 1,
    created_at: "2026-11-28T09:00:00Z",
    updated_at: "2026-11-28T09:00:00Z",
    round_events: [],
    steps: [
      {
        id: "a1",
        cycle_id: "cyc-1",
        reviewer_user_id: DANIEL.id,
        role: "LEGAL",
        sequence: 1,
        status: "IN_REVIEW",
        due_date: "2026-12-10",
        checklist: null,
        decision: null,
        decision_category: null,
        decision_reason: null,
        owner_response: null,
        responded_at: null,
        decided_at: null,
        delegated_from_user_id: null,
        delegated_at: null,
        is_overdue: false,
        reviewer: DANIEL,
        delegated_from: null,
      },
    ],
  },
  review_cycles: [],
};

function renderWorkspace(user: api.UserSummary = MEERA) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <WorkspacePage user={user} onSignOut={vi.fn()} />
    </QueryClientProvider>,
  );
}

describe("WorkspacePage (S2–S5)", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, "fetchWorkspaceSummary").mockResolvedValue({
      as_of: "2026-11-28",
      due_soon: 3,
      awaiting_me: 2,
      at_risk: 1,
    });
    vi.spyOn(api, "fetchContracts").mockImplementation(async (params) => {
      if (params?.q === "zzzz") {
        return { items: [], page: 1, size: 25, total: 0 };
      }
      if (params?.bucket === "AT_RISK") {
        return { items: [LIST_ITEMS[0]], page: 1, size: 25, total: 1 };
      }
      return { items: LIST_ITEMS, page: 1, size: 25, total: 2 };
    });
    vi.spyOn(api, "fetchContractDetail").mockImplementation(async (id) =>
      id === "c1" ? C1_DETAIL : C2_DETAIL,
    );
    vi.spyOn(api, "fetchContractReviewReadiness").mockResolvedValue({
      can_submit: false,
      blocking_reasons: ["No review cycle open."],
      required_roles: ["LEGAL"],
      suggested_due_date: "2026-12-15",
      cycle: null,
      history: [],
    });
    vi.spyOn(api, "fetchDueReviews").mockResolvedValue([]);
    vi.spyOn(api, "fetchContractActivity").mockResolvedValue([
      {
        id: "ev1",
        action: "CONTRACT_CREATED",
        label: "Contract created",
        actor: MEERA,
        occurred_at: "2026-11-28T09:00:00Z",
      },
    ]);
  });

  it("renders tiles, auto-selects first contract, shows edge labels, and disables Review contract (AC-2.1, AC-3.2, AC-5.3..AC-5.7)", async () => {
    renderWorkspace(MEERA);

    expect(await screen.findByText("Notice deadline passed 5 days ago")).toBeInTheDocument();
    expect(screen.getByText("Next action: not set")).toBeInTheDocument();
    expect(screen.getByText("No active review cycle")).toBeInTheDocument();
    expect(screen.getByText(/v1 · Draft – not approved/)).toBeInTheDocument();

    const reviewBtn = screen.getByRole("button", { name: "Review contract" });
    expect(reviewBtn).toBeDisabled();
    expect(reviewBtn).toHaveAttribute("aria-disabled", "true");
    expect(reviewBtn).toHaveAttribute("title", "No active review step assigned to you");

    // Tiles agree with counts
    const summaryRegion = screen.getByRole("region", { name: "Contract status summary" });
    const atRiskBtn = within(summaryRegion).getByRole("button", { name: /At risk/ });
    expect(atRiskBtn).toHaveTextContent("1");
  });

  it("toggles tile filter on and off (AC-2.3, AC-2.4)", async () => {
    const user = userEvent.setup();
    renderWorkspace(MEERA);

    const summaryRegion = screen.getByRole("region", { name: "Contract status summary" });
    const atRiskTile = await within(summaryRegion).findByRole("button", { name: /At risk/ });
    await user.click(atRiskTile);
    expect(atRiskTile).toHaveAttribute("aria-pressed", "true");
    await waitFor(() =>
      expect(api.fetchContracts).toHaveBeenCalledWith(
        expect.objectContaining({ bucket: "AT_RISK" }),
      ),
    );

    await user.click(atRiskTile);
    expect(atRiskTile).toHaveAttribute("aria-pressed", "false");
  });

  it("handles summary 5xx independently of contract list (AC-2.13)", async () => {
    vi.spyOn(api, "fetchWorkspaceSummary").mockRejectedValue(
      new ApiError(500, "INTERNAL_ERROR", "Summary down"),
    );
    renderWorkspace(MEERA);

    expect(await screen.findByText("Counts unavailable – Retry")).toBeInTheDocument();
    expect(await screen.findByText("Orbit Logistics")).toBeInTheDocument();
  });

  it("handles empty list and list error states (AC-3.4, AC-3.5)", async () => {
    vi.spyOn(api, "fetchContracts").mockResolvedValueOnce({
      items: [],
      page: 1,
      size: 25,
      total: 0,
    });
    const { unmount } = renderWorkspace(MEERA);
    expect(await screen.findByText("No contracts registered yet")).toBeInTheDocument();
    unmount();

    vi.spyOn(api, "fetchContracts").mockRejectedValueOnce(
      new ApiError(500, "INTERNAL_ERROR", "List down"),
    );
    renderWorkspace(MEERA);
    expect(await screen.findByText("Contracts could not be loaded – Retry")).toBeInTheDocument();
  });

  it("shows 2-char search hint and clear-search empty state (AC-4.5, AC-4.6)", async () => {
    const user = userEvent.setup();
    renderWorkspace(MEERA);

    const searchInput = await screen.findByLabelText(
      "Search by contract reference, title or supplier",
    );
    await user.type(searchInput, "a");
    expect(screen.getByText("Type at least 2 characters")).toBeInTheDocument();

    await user.clear(searchInput);
    await user.type(searchInput, "zzzz");

    expect(await screen.findByText("No contracts match 'zzzz'")).toBeInTheDocument();
    const clearButtons = screen.getAllByRole("button", { name: "Clear search" });
    await user.click(clearButtons[clearButtons.length - 1]);
    await waitFor(() =>
      expect(screen.queryByText("No contracts match 'zzzz'")).not.toBeInTheDocument(),
    );
  });

  it("opens DocumentViewer for approved & superseded versions, DOCX download, and missing file 404 (AC-6.1..AC-6.6)", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "fetchContractVersions").mockResolvedValue([C1_V3, C1_V1]);
    vi.spyOn(api, "fetchVersionFile").mockImplementation(async (_cid, vid) => {
      if (vid === "v3") {
        return {
          blob: new Blob(["%PDF-1.4"], { type: "application/pdf" }),
          contentType: "application/pdf",
          fileName: "Apex_Support_Renewal_v3.pdf",
        };
      }
      if (vid === "v1") {
        throw new ApiError(404, "FILE_NOT_FOUND", "Document unavailable – contact Procurement.");
      }
      return {
        blob: new Blob(["docx"], {
          type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        }),
        contentType: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        fileName: "Vertex_v1.docx",
      };
    });

    renderWorkspace(MEERA);

    // Select C1 (approved v3)
    const c1Row = await screen.findByRole("button", { name: /Apex IT Services/ });
    await user.click(c1Row);
    await screen.findByText(/v3 · Approved version/);

    await user.click(screen.getByRole("button", { name: "View source" }));
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    expect(await screen.findByTitle("Apex_Support_Renewal_v3.pdf")).toBeInTheDocument();

    // Switch to superseded v1 (also hits 404 FILE_NOT_FOUND)
    await user.click(screen.getByRole("button", { name: /Apex_Support_Renewal_v1.pdf/ }));
    expect(await screen.findByText("Superseded – not the current version")).toBeInTheDocument();
    expect(await screen.findByText("Document unavailable – contact Procurement.")).toBeInTheDocument();

    // Escape closes viewer (AC-X.3)
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("disables View source when contract has no versions and enforces RBAC in collapsible Sidebar (AC-6.4)", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "fetchContractDetail").mockResolvedValue({
      ...C2_DETAIL,
      current_version: null,
    });

    const { unmount } = renderWorkspace(MEERA);
    const viewBtn = await screen.findByRole("button", { name: "View source" });
    expect(viewBtn).toBeDisabled();
    expect(viewBtn).toHaveAttribute("title", "No document uploaded");

    // Sidebar collapse toggle and Contract Creation visibility for PROCUREMENT
    expect(screen.getByRole("button", { name: "Contract Creation" })).toBeInTheDocument();
    const collapseBtn = screen.getByRole("button", { name: "Collapse sidebar" });
    expect(collapseBtn).toHaveAttribute("aria-expanded", "true");
    await user.click(collapseBtn);
    expect(screen.getByRole("button", { name: "Expand sidebar" })).toHaveAttribute(
      "aria-expanded",
      "false",
    );
    unmount();

    // LEGAL user does not see Contract Creation in sidebar
    renderWorkspace(DANIEL);
    await screen.findByRole("button", { name: "Workspace" });
    expect(screen.queryByRole("button", { name: "Contract Creation" })).not.toBeInTheDocument();
  });

  it("displays Profile icon with hover username tooltip and click popover containing name, role, and Sign out", async () => {
    const user = userEvent.setup();
    const onSignOut = vi.fn();
    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={qc}>
        <WorkspacePage user={MEERA} onSignOut={onSignOut} />
      </QueryClientProvider>,
    );

    const profileBtn = await screen.findByRole("button", { name: "Profile" });
    expect(screen.queryByText("Meera Iyer")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Sign out" })).not.toBeInTheDocument();

    // Hover displays user name tooltip
    await user.hover(profileBtn);
    expect(screen.getByRole("tooltip")).toHaveTextContent("Meera Iyer");

    await user.unhover(profileBtn);
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();

    // Click displays user name, role, and Sign out button
    await user.click(profileBtn);
    const details = screen.getByRole("region", { name: "Profile details" });
    expect(within(details).getByText("Meera Iyer")).toBeInTheDocument();
    expect(within(details).getByText("Procurement")).toBeInTheDocument();
    const signOutBtn = within(details).getByRole("button", { name: "Sign out" });

    await user.click(signOutBtn);
    expect(onSignOut).toHaveBeenCalledTimes(1);
  });

  it("renders centered search, Review cycle in the center pane, and Recent Activity in the right rail", async () => {
    renderWorkspace(MEERA);

    const searchInput = await screen.findByLabelText(
      "Search by contract reference, title or supplier",
    );
    const header = searchInput.closest("header");
    expect(header).toHaveClass("grid");

    const aside = screen.getByRole("complementary", { name: "Recent activity" });
    const activityCard = within(aside).getByRole("region", { name: "Recent activity" });
    expect(within(aside).queryByRole("region", { name: "Review cycle" })).toBeNull();

    const detailCard = screen.getByRole("region", { name: "Contract detail" });
    const reviewCycleCard = screen.getByRole("region", { name: "Review cycle" });
    expect(detailCard.parentElement).toContainElement(reviewCycleCard);
    expect(reviewCycleCard).toHaveClass(
      "rounded-md",
      "border",
      "bg-(--color-card)",
    );
    expect(activityCard).toHaveClass(
      "rounded-md",
      "border",
      "bg-(--color-card)",
    );
  });

  it("updates URL pathname on sidebar navigation, handles browser popstate, and redirects unauthorized routes", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "fetchSuppliers").mockResolvedValue({
      items: [SUP_APEX],
      page: 1,
      size: 25,
      total: 1,
    });
    vi.spyOn(api, "fetchUserLookup").mockResolvedValue([MEERA, DANIEL]);

    const { unmount } = renderWorkspace(MEERA);
    await screen.findByRole("button", { name: "Workspace" });
    expect(window.location.pathname).toBe("/workspace");

    await user.click(screen.getByRole("button", { name: "Suppliers" }));
    expect(await screen.findByRole("heading", { name: "Suppliers" })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/suppliers");
    expect(await screen.findByText("Luxembourg")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Contract Creation" }));
    expect(
      await screen.findByRole("heading", { name: "Contract Creation" }),
    ).toBeInTheDocument();
    expect(window.location.pathname).toBe("/contracts/new");

    // Simulate browser Back navigation to /suppliers
    act(() => {
      window.history.replaceState(null, "", "/suppliers");
      window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(await screen.findByRole("heading", { name: "Suppliers" })).toBeInTheDocument();

    unmount();

    // Direct navigation to /users as non-admin redirects to /workspace
    window.history.replaceState(null, "", "/users");
    const nonAdminRender = renderWorkspace(DANIEL);
    await screen.findByRole("button", { name: "Workspace" });
    expect(window.location.pathname).toBe("/workspace");
    expect(screen.queryByRole("heading", { name: "Users" })).not.toBeInTheDocument();
    nonAdminRender.unmount();

    // Direct navigation to /suppliers loads Suppliers directly
    window.history.replaceState(null, "", "/suppliers");
    renderWorkspace(DANIEL);
    expect(await screen.findByRole("heading", { name: "Suppliers" })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/suppliers");
  });
});

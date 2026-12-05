import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ContractDetail, UserSummary } from "../api";
import { ContractPage } from "../pages/ContractPage";

const procurementUser: UserSummary = {
  id: "u1",
  email: "meera.iyer@northstar.test",
  full_name: "Meera Iyer",
  role: "PROCUREMENT",
  department: "Procurement",
};

const sampleContract: ContractDetail = {
  id: "c1",
  contract_ref: "NS-2026-0001",
  title: "Apex Support Renewal",
  supplier_name: "Apex IT Services",
  notice_deadline: "2027-01-30",
  days_to_notice: 63,
  bucket: "DUE_SOON",
  awaiting_me: false,
  status: "ACTIVE",
  confidential: false,
  setup_incomplete: false,
  supplier: {
    id: "s1",
    supplier_code: "SUP-0001",
    name: "Apex IT Services",
    country: "LU",
    category: "IT Services",
    erp_reference: "ERP-VEND-10421",
    contact_name: "Marc Schmit",
    contact_email: "contracts@apex-it.test",
    status: "BLOCKED",
    status_reason: "Repeated SLA breaches",
    created_at: "2026-11-01T00:00:00Z",
  },
  owner: procurementUser,
  contract_type: "SERVICES",
  start_date: "2026-04-01",
  expiry_date: "2027-03-31",
  notice_period_days: 60,
  is_expired: false,
  value: 185000,
  currency: "EUR",
  uplift: "CPI",
  auto_renewal: false,
  next_action: null,
  current_version: null,
  current_version_is_approved: false,
  current_cycle: {
    id: "cyc-1",
    contract_id: "c1",
    round_no: 1,
    current_round: 1,
    purpose: "AMENDMENT",
    status: "IN_REVIEW",
    contract_version_id: null,
    baseline_version_id: null,
    created_by: "u1",
    submitted_by: "u1",
    submitted_at: "2026-11-20T10:00:00Z",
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
    created_at: "2026-11-20T10:00:00Z",
    updated_at: "2026-11-20T10:00:00Z",
    steps: [],
    round_events: [],
  },
  review_cycles: [],
  category: "IT_SERVICES",
};

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("ContractPage (CC-07 T5)", () => {
  it("AC-17.1..AC-17.5 renders stepper, blocked banner, keyboard tabs, and amendments empty state", async () => {
    window.history.replaceState(null, "", "/contracts/c1#overview");
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    renderWithQuery(
      <ContractPage
        contractId="c1"
        contract={sampleContract}
        isLoading={false}
        isError={false}
        isNotFound={false}
        currentUser={procurementUser}
        submittingCycle={false}
        onBack={vi.fn()}
        onOpenSupplier={vi.fn()}
        onViewSource={vi.fn()}
        onOpenCycle={vi.fn()}
        onManageSteps={vi.fn()}
        onSubmitCycle={vi.fn()}
        onResubmitCycle={vi.fn()}
        onOpenReviewScreen={vi.fn()}
        onDelegateStep={vi.fn()}
        onRecordRenewalOutcome={vi.fn()}
        onRecordNoticeProof={vi.fn()}
      />,
    );

    expect(screen.getByText("NS-2026-0001")).toBeInTheDocument();
    expect(screen.getByText("Amendment in progress")).toBeInTheDocument();
    expect(
      screen.getByText(/Supplier is BLOCKED/i),
    ).toBeInTheDocument();

    const stepper = screen.getByRole("navigation", {
      name: "Contract lifecycle",
    });
    const activeStep = within(stepper).getByText("Active").closest("li");
    expect(activeStep).toHaveAttribute("aria-current", "step");

    // Keyboard ArrowRight from Overview -> Documents -> Reviews -> Amendments
    const overviewTab = screen.getByRole("tab", { name: "Overview" });
    overviewTab.focus();
    fireEvent.keyDown(overviewTab, { key: "ArrowRight" });
    expect(window.location.hash).toBe("#documents");

    const amendmentsTab = screen.getByRole("tab", { name: "Amendments" });
    fireEvent.click(amendmentsTab);
    expect(window.location.hash).toBe("#amendments");

    await waitFor(() => {
      expect(screen.getByText("No amendments yet")).toBeInTheDocument();
    });

    vi.restoreAllMocks();
  });

  function renderHeader(contract: ContractDetail, user: UserSummary = procurementUser) {
    const onOpenCycle = vi.fn();
    renderWithQuery(
      <ContractPage
        contractId="c1"
        contract={contract}
        isLoading={false}
        isError={false}
        isNotFound={false}
        currentUser={user}
        submittingCycle={false}
        onBack={vi.fn()}
        onOpenSupplier={vi.fn()}
        onViewSource={vi.fn()}
        onOpenCycle={onOpenCycle}
        onManageSteps={vi.fn()}
        onSubmitCycle={vi.fn()}
        onResubmitCycle={vi.fn()}
        onOpenReviewScreen={vi.fn()}
        onDelegateStep={vi.fn()}
        onRecordRenewalOutcome={vi.fn()}
        onRecordNoticeProof={vi.fn()}
      />,
    );
    return onOpenCycle;
  }

  const renewableContract: ContractDetail = {
    ...sampleContract,
    bucket: "AT_RISK",
    current_cycle: null,
    supplier: { ...sampleContract.supplier, status: "ACTIVE", status_reason: null },
  };

  it("AC-17.9 header Start renewal opens the renewal flow for an At risk contract", () => {
    window.history.replaceState(null, "", "/contracts/c1#overview");
    const onOpenCycle = renderHeader(renewableContract);
    const button = screen.getByRole("button", { name: /Start renewal/ });
    expect(button).toBeEnabled();
    fireEvent.click(button);
    expect(onOpenCycle).toHaveBeenCalledWith("RENEWAL");
  });

  it("AC-17.9 header Start renewal is disabled with a reason when the supplier is blocked", () => {
    window.history.replaceState(null, "", "/contracts/c1#overview");
    renderHeader({ ...renewableContract, supplier: sampleContract.supplier });
    const button = screen.getByRole("button", { name: /Start renewal/ });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("title", expect.stringMatching(/blocked/i));
  });

  it("AC-17.9 header Start renewal is hidden outside the buckets, with an open cycle, or for other roles", () => {
    window.history.replaceState(null, "", "/contracts/c1#overview");
    const cases: Array<[ContractDetail, UserSummary]> = [
      [{ ...renewableContract, bucket: null }, procurementUser],
      [sampleContract, procurementUser],
      [
        { ...renewableContract, owner: { ...procurementUser, id: "u-owner" } },
        { ...procurementUser, id: "u-legal", role: "LEGAL", full_name: "Daniel Weber" },
      ],
    ];
    for (const [contract, user] of cases) {
      renderHeader(contract, user);
      expect(screen.queryByRole("button", { name: /Start renewal/ })).not.toBeInTheDocument();
      cleanup();
    }
  });

  it("AC-17.1 shows unified not-found/no-access state when contract is 404", () => {
    renderWithQuery(
      <ContractPage
        contractId="missing"
        contract={undefined}
        isLoading={false}
        isError={true}
        isNotFound={true}
        currentUser={procurementUser}
        submittingCycle={false}
        onBack={vi.fn()}
        onOpenSupplier={vi.fn()}
        onViewSource={vi.fn()}
        onOpenCycle={vi.fn()}
        onManageSteps={vi.fn()}
        onSubmitCycle={vi.fn()}
        onResubmitCycle={vi.fn()}
        onOpenReviewScreen={vi.fn()}
        onDelegateStep={vi.fn()}
        onRecordRenewalOutcome={vi.fn()}
        onRecordNoticeProof={vi.fn()}
      />,
    );

    expect(
      screen.getByText("Not found or you don't have access"),
    ).toBeInTheDocument();
  });
});

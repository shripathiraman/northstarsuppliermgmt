import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  recordReviewStepDecision,
  type ContractDetail,
  type ContractListItem,
  type ReviewCycle,
  type ReviewView,
  type UserSummary,
} from "../api";
import { ContractList } from "../components/contracts/ContractList";
import { ContractDetail as ContractDetailView } from "../components/contracts/ContractDetail";
import { ResubmitCycleModal } from "../components/contracts/ResubmitCycleModal";
import { ReviewCyclePanel } from "../components/contracts/ReviewCyclePanel";
import { ReviewPanelModal } from "../components/contracts/ReviewPanelModal";

const KAVYA: UserSummary = {
  id: "u-kavya",
  email: "kavya.rao@northstar.test",
  full_name: "Kavya Rao",
  role: "BUSINESS_OWNER",
  department: "IT",
};

const MEERA: UserSummary = {
  id: "u-meera",
  email: "meera.iyer@northstar.test",
  full_name: "Meera Iyer",
  role: "PROCUREMENT",
  department: "Procurement",
};

const DANIEL: UserSummary = {
  id: "u-daniel",
  email: "daniel.weber@northstar.test",
  full_name: "Daniel Weber",
  role: "LEGAL",
  department: "Legal",
};

const ADMIN: UserSummary = {
  id: "u-admin",
  email: "admin@northstar.test",
  full_name: "Admin",
  role: "ADMIN",
  department: "IT",
};

function makeCycle(overrides: Partial<ReviewCycle> = {}): ReviewCycle {
  return {
    id: "cyc-1",
    contract_id: "c8-id",
    round_no: 1,
    current_round: 1,
    purpose: "RENEWAL",
    status: "IN_REVIEW",
    contract_version_id: "ver-1",
    baseline_version_id: null,
    created_by: KAVYA.id,
    submitted_by: KAVYA.id,
    submitted_at: "2026-11-29T10:00:00Z",
    closed_at: null,
    proposed_value: 120000,
    proposed_currency: "EUR",
    proposed_start_date: null,
    proposed_expiry_date: "2028-01-31",
    proposed_notice_period_days: 60,
    proposed_uplift: "CPI capped 3%",
    proposed_auto_renewal: true,
    change_summary: "12-month extension",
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
    version: 3,
    created_at: "2026-11-29T10:00:00Z",
    updated_at: "2026-11-29T10:00:00Z",
    round_events: [],
    steps: [
      {
        id: "step-1",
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
    ...overrides,
  };
}

function makeContract(overrides: Partial<ContractDetail> = {}): ContractDetail {
  return {
    id: "c8-id",
    contract_ref: "NS-2026-0008",
    title: "Apex IT Services – Managed Support 2025",
    supplier_name: "Apex IT Services Ltd",
    contract_type: "SERVICES",
    category: "IT_SERVICES",
    source_reference: null,
    status: "ACTIVE",
    start_date: "2025-02-01",
    effective_date: "2025-02-01",
    expiry_date: "2027-01-31",
    notice_period_days: 60,
    notice_deadline: "2026-12-02",
    days_to_notice: 4,
    bucket: "AT_RISK",
    is_expired: false,
    awaiting_me: false,
    confidential: false,
    setup_incomplete: false,
    value: 120000,
    currency: "EUR",
    uplift: "CPI capped 3%",
    auto_renewal: true,
    version: 3,
    supplier: {
      id: "sup-8",
      supplier_code: "SUP-0008",
      name: "Apex IT Services Ltd",
      country: "IE",
      category: "IT Services",
      erp_reference: "ERP-10428",
      contact_name: "Liam",
      contact_email: "liam@apex-it.test",
      status: "ACTIVE",
      version: 1,
      created_at: "2025-02-01T09:00:00Z",
    },
    owner: KAVYA,
    next_action: {
      text: "Renewal decision due",
      owner: KAVYA,
      due_date: "2026-12-02",
    },
    current_version: {
      id: "ver-1",
      version_no: 1,
      version_status: "APPROVED",
      is_signed: true,
      file_name: "Apex_v1.pdf",
      mime_type: "application/pdf",
      size_bytes: 1024,
      sha256: "abc123",
      note: "Executed agreement",
      uploaded_by: MEERA,
      uploaded_at: "2025-02-01T09:00:00Z",
    },
    current_version_is_approved: true,
    current_cycle: makeCycle(),
    review_cycles: [],
    ...overrides,
  };
}

function makeView(cycle: ReviewCycle, overrides: Partial<ReviewView> = {}): ReviewView {
  return {
    cycle_id: cycle.id,
    contract_id: cycle.contract_id,
    contract_ref: "NS-2026-0008",
    contract_title: "Apex IT Services – Managed Support 2025",
    category: "IT_SERVICES",
    purpose: cycle.purpose,
    status: cycle.status,
    current_round: cycle.current_round,
    document_version_id: "ver-1",
    document_version_no: 1,
    document_file_name: "Apex_v1.pdf",
    document_mime_type: "application/pdf",
    document_note: "Executed agreement",
    baseline_version_no: 1,
    new_document_uploaded: false,
    what_changed: [
      {
        field: "expiry_date",
        label: "Expiry date",
        previous: "2027-01-31",
        current: "2028-01-31",
      },
    ],
    key_terms: {
      value: 120000,
      currency: "EUR",
      uplift: "CPI capped 3%",
      start_date: "2025-02-01",
      expiry_date: "2027-01-31",
      notice_period_days: 60,
      notice_deadline: "2026-12-02",
      auto_renewal: true,
    },
    active_step: cycle.steps[0] ?? null,
    my_step: cycle.steps[0] ?? null,
    checklist: [
      { key: "liability", label: "Liability & indemnity", checked: false },
      { key: "termination", label: "Termination rights", checked: false },
      { key: "data_protection", label: "Data protection / DPA", checked: false },
    ],
    recorded_decision_current_round: null,
    recorded_at_current_round: null,
    recorded_reason_current_round: null,
    round_events: [],
    ...overrides,
  };
}

function withQuery(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("CC-06 Unified ReviewPanelModal & Renewal", () => {
  it("AC-16.36..AC-16.38 renders what-changed, key terms, role checklist, and requires category/reason on Return", async () => {
    const user = userEvent.setup();
    const cycle = makeCycle();
    const contract = makeContract({ current_cycle: cycle });
    const view = makeView(cycle);

    withQuery(
      <ReviewPanelModal
        contract={contract}
        cycle={cycle}
        currentUser={DANIEL}
        initialView={view}
        onViewSource={vi.fn()}
        onClose={vi.fn()}
        onSubmitted={vi.fn()}
      />,
    );

    expect(screen.getByText("What changed")).toBeInTheDocument();
    expect(screen.getByText("2028-01-31")).toBeInTheDocument();
    expect(screen.getByText("CPI capped 3%")).toBeInTheDocument();
    expect(screen.getByText("Yes (auto-renews unless notice sent)")).toBeInTheDocument();
    expect(screen.getByText("Liability & indemnity")).toBeInTheDocument();
    expect(screen.queryByText(/^Recorded:/)).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Return" }));
    expect(
      await screen.findByText("Provide a reason before choosing Return."),
    ).toBeInTheDocument();
  });

  it("AC-16.12..AC-16.15 blocks Admin from deciding in ReviewPanelModal and shows Recorded banner for current round only", () => {
    const cycle = makeCycle();
    const contract = makeContract({ current_cycle: cycle });
    const view = makeView(cycle, {
      recorded_decision_current_round: "APPROVE",
      recorded_at_current_round: "2026-11-29T12:00:00Z",
      recorded_reason_current_round: "Terms acceptable",
    });

    withQuery(
      <ReviewPanelModal
        contract={contract}
        cycle={cycle}
        currentUser={ADMIN}
        initialView={view}
        onViewSource={vi.fn()}
        onClose={vi.fn()}
        onSubmitted={vi.fn()}
      />,
    );

    expect(screen.getByText(/Recorded: Approved/)).toBeInTheDocument();
    expect(screen.getByText(/Admin has read-only oversight/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
  });

  it("AC-13.14 ReviewCyclePanel gates renewal outcome and shows notice on-time badge", () => {
    const cycle = makeCycle({
      purpose: "RENEWAL",
      status: "APPROVED",
      renewal_decision: "TERMINATE",
      renewal_decision_reason: "Consolidating suppliers",
      notice_sent_at: "2026-11-29T09:00:00Z",
      notice_method: "REGISTERED_LETTER",
      notice_reference: "TERM-C8-001",
      notice_on_time: true,
    });
    const contract = makeContract({ current_cycle: cycle });

    render(
      <ReviewCyclePanel
        contract={contract}
        currentUser={KAVYA}
        submittingCycle={false}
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

    expect(screen.getByText(/TERM-C8-001/)).toBeInTheDocument();
    expect(screen.getByText("On time")).toBeInTheDocument();
  });

  it("AC-13.15 ContractList shows Renewal open badge and recordReviewStepDecision sends If-Match", async () => {
    const item: ContractListItem = {
      id: "c8-id",
      contract_ref: "NS-2026-0008",
      title: "Apex IT Services – Managed Support 2025",
      supplier_name: "Apex IT Services Ltd",
      status: "ACTIVE",
      notice_deadline: "2026-12-02",
      days_to_notice: 4,
      bucket: "AT_RISK",
      awaiting_me: false,
      confidential: false,
      setup_incomplete: false,
    };

    render(
      <ContractList
        items={[item]}
        total={1}
        selectedId={null}
        activeSearch=""
        activeBucket={null}
        isLoading={false}
        isError={false}
        isLoadingMore={false}
        onSelect={vi.fn()}
        onLoadMore={vi.fn()}
        onClearSearch={vi.fn()}
        onRetry={vi.fn()}
        openRenewalContractIds={new Set(["c8-id"])}
      />,
    );
    expect(screen.getByText("Renewal open")).toBeInTheDocument();

    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify(makeCycle()), {
        status: 200,
        headers: { "Content-Type": "application/json", ETag: '"8"' },
      }),
    );
    await recordReviewStepDecision("cyc-1", "step-1", { decision: "APPROVE" }, 7);
    const [, init] = fetchMock.mock.calls[0];
    expect(new Headers(init?.headers).get("If-Match")).toBe('"7"');
  });

  it("allows Upload new version on ACTIVE contract during active cycle", () => {
    const activeContract = makeContract({ status: "ACTIVE" });
    render(
      <ContractDetailView
        contract={activeContract}
        isLoading={false}
        isError={false}
        isNotFound={false}
        hasAnyContracts={true}
        onViewSource={vi.fn()}
        onUploadVersion={vi.fn()}
        allowUploadDuringCycle={true}
      />,
    );
    expect(screen.getByRole("button", { name: /Upload new version/i })).toBeInTheDocument();
  });

  it("ResubmitCycleModal requires new version or written response to returned step", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify(makeCycle({ status: "IN_REVIEW", current_round: 2 })), {
        status: 200,
        headers: { "Content-Type": "application/json", ETag: '"4"' },
      }),
    );
    const contract = makeContract({ status: "ACTIVE" });
    const returnedCycle = makeCycle({
      status: "RETURNED",
      steps: [
        {
          id: "step-ret",
          cycle_id: "cyc-1",
          reviewer_user_id: DANIEL.id,
          role: "LEGAL",
          sequence: 1,
          status: "RETURNED",
          due_date: "2026-12-10",
          checklist: null,
          decision: "RETURN",
          decision_category: "PRICING",
          decision_reason: "Pricing uplift not budgeted",
          owner_response: null,
          responded_at: null,
          decided_at: "2026-11-29T11:00:00Z",
          delegated_from_user_id: null,
          delegated_at: null,
          is_overdue: false,
          reviewer: DANIEL,
          delegated_from: null,
        },
      ],
    });
    const onResubmitted = vi.fn();

    render(
      <ResubmitCycleModal
        contract={contract}
        cycle={returnedCycle}
        onClose={vi.fn()}
        onResubmitted={onResubmitted}
        onReload={vi.fn()}
      />,
    );

    expect(screen.getByText(/Pricing uplift not budgeted/i)).toBeInTheDocument();
    const submitBtn = screen.getByRole("button", { name: /Resubmit for review/i });
    expect(submitBtn).toBeDisabled();

    await user.type(screen.getByLabelText(/Response to Daniel Weber/i), "Reduced uplift to 3%");
    expect(submitBtn).toBeEnabled();
    await user.click(submitBtn);
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(onResubmitted).toHaveBeenCalledTimes(1));
  });
});

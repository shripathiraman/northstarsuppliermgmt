import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  submitApprovalDecision,
  type ContractDetail,
  type ContractListItem,
  type RenewalCase,
  type UserSummary,
} from "../api";
import { ContractList } from "../components/contracts/ContractList";
import { ContractDetail as ContractDetailView } from "../components/contracts/ContractDetail";
import { ResubmitRenewalModal } from "../components/contracts/RenewalDialogs";
import { RenewalSection } from "../components/contracts/RenewalSection";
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
    approvals: [],
    ...overrides,
  };
}

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("CC-04 Review UI, Renewal UI, and Workspace wiring", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("AC-13.12 Review panel requires reason on Return, sends If-Match on Approve, and shows recorded outcome", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json", ETag: '"4"' },
      }),
    );

    const contract = makeContract({
      status: "IN_REVIEW",
      approvals: [
        {
          id: "app-1",
          approver_user_id: DANIEL.id,
          approver: DANIEL,
          approver_role: "LEGAL",
          sequence: 1,
          status: "PENDING",
          due_date: "2026-12-10",
        },
      ],
    });
    const onSubmitted = vi.fn();

    renderWithQuery(
      <ReviewPanelModal
        contract={contract}
        pendingApproval={contract.approvals[0]}
        onViewSource={vi.fn()}
        onClose={vi.fn()}
        onSubmitted={onSubmitted}
      />,
    );

    expect(screen.getByText("Apex IT Services Ltd")).toBeInTheDocument();
    expect(screen.getByText(/v1 \(APPROVED\)/)).toBeInTheDocument();

    // Return without reason shows inline error and does not call API
    await user.click(screen.getByRole("button", { name: /Return/i }));
    expect(
      screen.getByText("A reason is required when returning a contract."),
    ).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();

    // Approve sends If-Match and expected_version_id and shows recorded outcome
    await user.click(screen.getByRole("button", { name: /Approve/i }));
    await waitFor(() => {
      expect(screen.getByText(/Recorded: Approved/i)).toBeInTheDocument();
    });
    expect(onSubmitted).toHaveBeenCalledTimes(1);
    const [, init] = fetchMock.mock.calls[0];
    const headers = new Headers(init?.headers);
    expect(headers.get("If-Match")).toBe('"3"');
    expect(JSON.parse(String(init?.body))).toMatchObject({
      decision: "DONE",
      expected_version_id: "ver-1",
    });
  });

  it("AC-13.13 Review panel shows stale-version warning when renewal review version differs", () => {
    const contract = makeContract();
    const renewalCase: RenewalCase = {
      id: "rc-1",
      contract_id: contract.id,
      status: "IN_REVIEW",
      started_by: KAVYA.id,
      started_at: "2026-11-29T10:00:00Z",
      reason: "60-day notice window",
      recommendation: null,
      recommendation_reason: null,
      recommended_by: null,
      recommended_at: null,
      decision: null,
      decision_reason: null,
      decided_by: null,
      decided_at: null,
      new_expiry_date: null,
      new_notice_period_days: null,
      notice_sent_at: null,
      notice_method: null,
      notice_reference: null,
      notice_on_time: null,
      version: 2,
      created_at: "2026-11-29T10:00:00Z",
      updated_at: "2026-11-29T10:00:00Z",
      reviews: [
        {
          id: "rev-1",
          renewal_case_id: "rc-1",
          reviewer_user_id: DANIEL.id,
          reviewer_role: "LEGAL",
          sequence: 1,
          status: "PENDING",
          decision_reason: null,
          contract_version_id: "ver-old",
          decided_at: null,
        },
      ],
    };

    renderWithQuery(
      <ReviewPanelModal
        contract={contract}
        pendingRenewalReview={renewalCase.reviews[0]}
        renewalCase={renewalCase}
        onViewSource={vi.fn()}
        onClose={vi.fn()}
        onSubmitted={vi.fn()}
      />,
    );

    expect(
      screen.getByText(/newer document version was uploaded since this review was assigned/i),
    ).toBeInTheDocument();
  });

  it("AC-13.14 RenewalSection gates actions by role and renders On time notice badge", () => {
    const contract = makeContract();
    const decidedCase: RenewalCase = {
      id: "rc-1",
      contract_id: contract.id,
      status: "DECIDED",
      started_by: KAVYA.id,
      started_at: "2026-11-29T10:00:00Z",
      reason: "Notice deadline approaching",
      recommendation: "TERMINATE",
      recommendation_reason: "Consolidating suppliers",
      recommended_by: KAVYA.id,
      recommended_at: "2026-11-29T11:00:00Z",
      decision: "TERMINATE",
      decision_reason: "Approved termination",
      decided_by: MEERA.id,
      decided_at: "2026-11-29T12:00:00Z",
      new_expiry_date: null,
      new_notice_period_days: null,
      notice_sent_at: "2026-11-30T10:00:00Z",
      notice_method: "EMAIL",
      notice_reference: "TERM-C8-001",
      notice_on_time: true,
      version: 5,
      created_at: "2026-11-29T10:00:00Z",
      updated_at: "2026-11-29T12:00:00Z",
      reviews: [],
    };

    const { rerender } = render(
      <RenewalSection
        contract={contract}
        currentUser={DANIEL}
        onStartRenewal={vi.fn()}
        onAssignReviewers={vi.fn()}
        onResubmit={vi.fn()}
        onRecommend={vi.fn()}
        onDecide={vi.fn()}
        onRecordNotice={vi.fn()}
      />,
    );
    // Legal (non-owner, non-Procurement) cannot start renewal
    expect(screen.queryByRole("button", { name: /Start renewal/i })).not.toBeInTheDocument();

    rerender(
      <RenewalSection
        contract={contract}
        currentUser={KAVYA}
        renewalCase={decidedCase}
        onStartRenewal={vi.fn()}
        onAssignReviewers={vi.fn()}
        onResubmit={vi.fn()}
        onRecommend={vi.fn()}
        onDecide={vi.fn()}
        onRecordNotice={vi.fn()}
      />,
    );
    expect(screen.getByText(/TERM-C8-001/)).toBeInTheDocument();
    expect(screen.getByText("On time")).toBeInTheDocument();
  });

  it("AC-13.15 ContractList shows Renewal open badge and submitApprovalDecision sends If-Match", async () => {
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
      new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    await submitApprovalDecision("c8-id", "DONE", undefined, "ver-1", 7);
    const [, init] = fetchMock.mock.calls[0];
    expect(new Headers(init?.headers).get("If-Match")).toBe('"7"');
  });

  it("shows Submit for review on DRAFT contracts and Upload new version on ACTIVE contracts with open renewal", () => {
    const draftContract = makeContract({
      status: "DRAFT",
      approvals: [
        {
          id: "app-1",
          approver_user_id: DANIEL.id,
          approver: DANIEL,
          approver_role: "LEGAL",
          sequence: 1,
          status: "PENDING",
          due_date: "2026-12-10",
        },
      ],
    });
    const onSubmit = vi.fn();
    const { rerender } = render(
      <ContractDetailView
        contract={draftContract}
        isLoading={false}
        isError={false}
        isNotFound={false}
        hasAnyContracts={true}
        onViewSource={vi.fn()}
        onSubmitForReview={onSubmit}
      />,
    );
    const submitBtn = screen.getByRole("button", { name: /Submit for review/i });
    expect(submitBtn).toBeEnabled();

    const activeContract = makeContract({ status: "ACTIVE" });
    rerender(
      <ContractDetailView
        contract={activeContract}
        isLoading={false}
        isError={false}
        isNotFound={false}
        hasAnyContracts={true}
        onViewSource={vi.fn()}
        onUploadVersion={vi.fn()}
        allowUploadDuringRenewal={true}
      />,
    );
    expect(screen.getByRole("button", { name: /Upload new version/i })).toBeInTheDocument();
  });

  it("ResubmitRenewalModal warns when no new version uploaded and requires a response note", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ id: "rc-1", status: "IN_REVIEW", version: 4 }), {
        status: 200,
        headers: { "Content-Type": "application/json", ETag: '"4"' },
      }),
    );
    const contract = makeContract({ status: "ACTIVE", value: 120000, currency: "EUR" });
    const renewalCase: RenewalCase = {
      id: "rc-1",
      contract_id: contract.id,
      status: "OPEN",
      started_by: KAVYA.id,
      started_at: "2026-11-29T10:00:00Z",
      reason: "60-day notice window",
      recommendation: null,
      recommendation_reason: null,
      recommended_by: null,
      recommended_at: null,
      decision: null,
      decision_reason: null,
      decided_by: null,
      decided_at: null,
      new_expiry_date: null,
      new_notice_period_days: null,
      notice_sent_at: null,
      notice_method: null,
      notice_reference: null,
      notice_on_time: null,
      returned_at_version_no: 1,
      version: 3,
      created_at: "2026-11-29T10:00:00Z",
      updated_at: "2026-11-29T10:00:00Z",
      reviews: [
        {
          id: "rev-1",
          renewal_case_id: "rc-1",
          reviewer_user_id: DANIEL.id,
          reviewer_role: "FINANCE",
          sequence: 1,
          status: "RETURNED",
          decision_reason: "Pricing uplift not budgeted",
          contract_version_id: "ver-1",
          decided_at: "2026-11-29T11:00:00Z",
        },
      ],
    };
    const onSuccess = vi.fn();

    render(
      <ResubmitRenewalModal
        contract={contract}
        renewalCase={renewalCase}
        onClose={vi.fn()}
        onSuccess={onSuccess}
      />,
    );

    expect(
      screen.getByText(/No new document version has been uploaded since this review was returned/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/Pricing uplift not budgeted/i)).toBeInTheDocument();

    // Submit without note -> inline error
    await user.click(screen.getByRole("button", { name: /Resubmit for review/i }));
    expect(
      screen.getByText("Please enter a response note explaining what changed."),
    ).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();

    // Fill note and submit
    await user.type(screen.getByLabelText(/Response note/i), "Reduced uplift to 3%");
    await user.click(screen.getByRole("button", { name: /Resubmit for review/i }));
    expect(
      await screen.findByText(/Upload a new document version or update at least one proposed renewal term/i),
    ).toBeInTheDocument();

    const valueInput = screen.getByLabelText(/Proposed value/i);
    await user.clear(valueInput);
    await user.type(valueInput, "123600");
    await user.click(screen.getByRole("button", { name: /Resubmit for review/i }));
    await waitFor(() => expect(onSuccess).toHaveBeenCalledTimes(1));
  });
});

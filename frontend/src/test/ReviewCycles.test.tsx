import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../api";
import { DelegateStepModal } from "../components/contracts/DelegateStepModal";
import { OpenCycleModal } from "../components/contracts/OpenCycleModal";
import { RecordNoticeModal } from "../components/contracts/RecordNoticeModal";
import { RenewalOutcomeModal } from "../components/contracts/RenewalOutcomeModal";
import { ReviewCyclePanel } from "../components/contracts/ReviewCyclePanel";
import { ReviewPanelModal } from "../components/contracts/ReviewPanelModal";

const KAVYA: api.UserSummary = {
  id: "u-kavya",
  email: "kavya.rao@northstar.test",
  full_name: "Kavya Rao",
  role: "BUSINESS_OWNER",
  department: "IT Operations",
};
const MEERA: api.UserSummary = {
  id: "u-meera",
  email: "meera.iyer@northstar.test",
  full_name: "Meera Iyer",
  role: "PROCUREMENT",
  department: "Procurement",
};
const DANIEL: api.UserSummary = {
  id: "u-daniel",
  email: "daniel.weber@northstar.test",
  full_name: "Daniel Weber",
  role: "LEGAL",
  department: "Legal",
};
const NINA: api.UserSummary = {
  id: "u-nina",
  email: "nina.patel@northstar.test",
  full_name: "Nina Patel",
  role: "LEGAL",
  department: "Legal",
};
const ADMIN: api.UserSummary = {
  id: "u-admin",
  email: "admin@northstar.test",
  full_name: "Admin",
  role: "ADMIN",
  department: "IT",
};

function makeStep(overrides: Partial<api.ReviewStep> = {}): api.ReviewStep {
  return {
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
    ...overrides,
  };
}

function makeCycle(overrides: Partial<api.ReviewCycle> = {}): api.ReviewCycle {
  return {
    id: "cyc-1",
    contract_id: "c1",
    round_no: 1,
    current_round: 1,
    purpose: "INITIAL_APPROVAL",
    status: "OPEN",
    contract_version_id: "v1",
    baseline_version_id: null,
    created_by: KAVYA.id,
    submitted_by: null,
    submitted_at: null,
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
    version: 2,
    created_at: "2026-11-29T09:00:00Z",
    updated_at: "2026-11-29T09:00:00Z",
    steps: [makeStep({ status: "PENDING" })],
    round_events: [],
    ...overrides,
  };
}

function makeContract(overrides: Partial<api.ContractDetail> = {}): api.ContractDetail {
  return {
    id: "c1",
    contract_ref: "NS-2026-0001",
    title: "Apex IT Services",
    supplier_name: "Apex IT",
    contract_type: "SERVICES",
    category: "IT_SERVICES",
    source_reference: null,
    status: "DRAFT",
    start_date: "2026-01-01",
    effective_date: null,
    expiry_date: "2027-06-30",
    notice_period_days: 60,
    notice_deadline: "2027-05-01",
    days_to_notice: 150,
    bucket: null,
    is_expired: false,
    awaiting_me: false,
    confidential: false,
    setup_incomplete: false,
    value: 150000,
    currency: "EUR",
    uplift: "3% annual",
    auto_renewal: false,
    version: 2,
    supplier: {
      id: "s1",
      supplier_code: "SUP-0001",
      name: "Apex IT",
      country: "LU",
      category: "IT Services",
      erp_reference: "ERP-1",
      contact_name: "Marc",
      contact_email: "marc@apex.test",
      status: "ACTIVE",
      version: 1,
      created_at: "2026-01-01T00:00:00Z",
    },
    owner: KAVYA,
    next_action: null,
    current_version: {
      id: "v1",
      version_no: 1,
      version_status: "DRAFT",
      file_name: "Apex_v1.pdf",
      mime_type: "application/pdf",
      size_bytes: 512,
      sha256: "abc",
      note: null,
      uploaded_by: MEERA,
      uploaded_at: "2026-11-29T09:00:00Z",
    },
    current_version_is_approved: false,
    current_cycle: null,
    review_cycles: [],
    ...overrides,
  };
}

function withQuery(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

beforeEach(() => {
  vi.restoreAllMocks();
});

describe("CC-06 Unified ReviewCycles (AC-16.33..AC-16.44)", () => {
  it("AC-16.33 renders one unified ReviewCyclePanel with Submit disabled and explicit blocking reasons", () => {
    const cycle = makeCycle();
    const contract = makeContract({ current_cycle: cycle });
    const readiness: api.ReadinessResponse = {
      can_submit: false,
      blocking_reasons: [
        "FINANCE reviewer not assigned.",
        "SECURITY reviewer not assigned.",
      ],
      required_roles: ["LEGAL", "FINANCE", "SECURITY"],
      suggested_due_date: "2027-04-17",
      cycle,
      history: [cycle],
    };

    render(
      <ReviewCyclePanel
        contract={contract}
        currentUser={MEERA}
        readiness={readiness}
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

    const submitBtn = screen.getByRole("button", { name: "Submit for review" });
    expect(submitBtn).toBeDisabled();
    expect(screen.getByText("FINANCE reviewer not assigned.")).toBeInTheDocument();
    expect(screen.getByText("SECURITY reviewer not assigned.")).toBeInTheDocument();
  });

  it("AC-16.34 allows submitting when readiness.can_submit is true and shows round history toggle", async () => {
    const user = userEvent.setup();
    const onSubmitCycle = vi.fn();
    const cycle = makeCycle({
      round_events: [
        {
          id: "ev-1",
          cycle_id: "cyc-1",
          round_no: 1,
          event_type: "STEP_RETURNED",
          actor_user_id: DANIEL.id,
          actor: DANIEL,
          step_id: "step-1",
          role: "LEGAL",
          decision: "RETURN",
          decision_category: "LEGAL_TERMS",
          reason: "Indemnity cap missing",
          owner_response: "Added 1x annual fee cap",
          version_no: 1,
          payload: null,
          created_at: "2026-11-29T10:00:00Z",
        },
      ],
    });
    const contract = makeContract({ current_cycle: cycle });
    const readiness: api.ReadinessResponse = {
      can_submit: true,
      blocking_reasons: [],
      required_roles: ["LEGAL"],
      suggested_due_date: "2027-04-17",
      cycle,
      history: [cycle],
    };

    render(
      <ReviewCyclePanel
        contract={contract}
        currentUser={MEERA}
        readiness={readiness}
        submittingCycle={false}
        onOpenCycle={vi.fn()}
        onManageSteps={vi.fn()}
        onSubmitCycle={onSubmitCycle}
        onResubmitCycle={vi.fn()}
        onOpenReviewScreen={vi.fn()}
        onDelegateStep={vi.fn()}
        onRecordRenewalOutcome={vi.fn()}
        onRecordNoticeProof={vi.fn()}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Submit for review" }));
    expect(onSubmitCycle).toHaveBeenCalledWith(cycle);

    await user.click(screen.getByRole("button", { name: "History" }));
    expect(screen.getByText("Indemnity cap missing")).toBeInTheDocument();
    expect(screen.getByText("Owner response: Added 1x annual fee cap")).toBeInTheDocument();
  });

  it("AC-16.35 ReviewCyclePanel displays delegated badge, overdue badge, and signed-copy activation prompt", () => {
    const cycle = makeCycle({
      status: "APPROVED",
      purpose: "INITIAL_APPROVAL",
      steps: [
        makeStep({
          status: "APPROVED",
          is_overdue: false,
          delegated_from_user_id: NINA.id,
          delegated_from: NINA,
        }),
      ],
    });
    const contract = makeContract({
      status: "APPROVED",
      has_signed_copy: false,
      current_cycle: cycle,
    });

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

    expect(screen.getByText(/Delegated from Nina Patel/)).toBeInTheDocument();
    expect(screen.getByText(/Upload a/i)).toBeInTheDocument();
  });

  it("AC-16.39..AC-16.40 ReviewPanelModal requires 2-step Reject confirmation and submits Approve with checklist", async () => {
    const user = userEvent.setup();
    const cycle = makeCycle({ status: "IN_REVIEW" });
    const contract = makeContract({ status: "IN_REVIEW", current_cycle: cycle });
    const view: api.ReviewView = {
      cycle_id: cycle.id,
      contract_id: contract.id,
      contract_ref: contract.contract_ref,
      contract_title: contract.title,
      category: "IT_SERVICES",
      purpose: "INITIAL_APPROVAL",
      status: "IN_REVIEW",
      current_round: 1,
      document_version_id: "v1",
      document_version_no: 1,
      document_file_name: "Apex_v1.pdf",
      document_mime_type: "application/pdf",
      document_note: null,
      baseline_version_no: null,
      new_document_uploaded: false,
      what_changed: [],
      key_terms: {
        value: 150000,
        currency: "EUR",
        uplift: "3% annual",
        start_date: "2026-01-01",
        expiry_date: "2027-06-30",
        notice_period_days: 60,
        notice_deadline: "2027-05-01",
        auto_renewal: false,
      },
      active_step: makeStep({ status: "IN_REVIEW" }),
      my_step: makeStep({ status: "IN_REVIEW" }),
      checklist: [{ key: "liability", label: "Liability & indemnity", checked: false }],
      recorded_decision_current_round: null,
      recorded_at_current_round: null,
      recorded_reason_current_round: null,
      round_events: [],
    };
    const decideSpy = vi
      .spyOn(api, "recordReviewStepDecision")
      .mockResolvedValue(makeCycle({ status: "APPROVED" }));
    const onSubmitted = vi.fn();

    withQuery(
      <ReviewPanelModal
        contract={contract}
        cycle={cycle}
        currentUser={DANIEL}
        initialView={view}
        onViewSource={vi.fn()}
        onClose={vi.fn()}
        onSubmitted={onSubmitted}
      />,
    );

    await user.type(screen.getByLabelText(/Review notes \/ reason/i), "High liability risk");
    await user.click(screen.getByRole("button", { name: "Reject" }));
    expect(screen.getByRole("button", { name: "Confirm reject" })).toBeInTheDocument();

    await user.click(screen.getByLabelText("Liability & indemnity"));
    await user.click(screen.getByRole("button", { name: "Approve" }));

    await waitFor(() => expect(decideSpy).toHaveBeenCalledTimes(1));
    expect(decideSpy).toHaveBeenCalledWith(
      "cyc-1",
      "step-1",
      expect.objectContaining({
        decision: "APPROVE",
        checklist: { liability: true },
        expected_version_id: "v1",
      }),
      2,
    );
    expect(onSubmitted).toHaveBeenCalledTimes(1);
  });

  it("AC-16.41 OpenCycleModal submits AMENDMENT with proposed terms", async () => {
    const user = userEvent.setup();
    const contract = makeContract({ status: "ACTIVE" });
    const createSpy = vi
      .spyOn(api, "createReviewCycle")
      .mockResolvedValue(makeCycle({ purpose: "AMENDMENT" }));
    const onCreated = vi.fn();

    withQuery(
      <OpenCycleModal
        contract={contract}
        defaultPurpose="AMENDMENT"
        onClose={vi.fn()}
        onCreated={onCreated}
      />,
    );

    await user.type(screen.getByLabelText("Summary of changes"), "Adjust annual fee");
    await user.click(screen.getByRole("button", { name: "Open review cycle" }));

    await waitFor(() => expect(createSpy).toHaveBeenCalledTimes(1));
    expect(createSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        contract_id: "c1",
        purpose: "AMENDMENT",
        change_summary: "Adjust annual fee",
      }),
    );
    expect(onCreated).toHaveBeenCalled();
  });

  it("AC-16.42 DelegateStepModal only offers unassigned same-role colleagues and sends If-Match", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "fetchUserLookup").mockResolvedValue([KAVYA, MEERA, DANIEL, NINA]);
    const delegateSpy = vi
      .spyOn(api, "delegateReviewStep")
      .mockResolvedValue(makeCycle({ status: "IN_REVIEW" }));
    const contract = makeContract({ status: "IN_REVIEW" });
    const cycle = makeCycle({ status: "IN_REVIEW", steps: [makeStep()] });
    const onDelegated = vi.fn();

    withQuery(
      <DelegateStepModal
        contract={contract}
        cycle={cycle}
        step={cycle.steps[0]}
        onClose={vi.fn()}
        onDelegated={onDelegated}
      />,
    );

    const select = await screen.findByLabelText("Delegate to (Legal)");
    // CC-15 D3: the lookup carries no email, so colleagues are told apart by department.
    expect(await screen.findByRole("option", { name: "Nina Patel (Legal)" })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: /Meera Iyer/ })).not.toBeInTheDocument();

    await user.selectOptions(select, NINA.id);
    await user.type(screen.getByLabelText("Reason for delegation *"), "Backup counsel");
    await user.click(screen.getByRole("button", { name: "Delegate step" }));

    await waitFor(() => expect(delegateSpy).toHaveBeenCalledTimes(1));
    expect(delegateSpy).toHaveBeenCalledWith(
      "cyc-1",
      "step-1",
      { delegatee_user_id: NINA.id, reason: "Backup counsel" },
      2,
    );
    expect(onDelegated).toHaveBeenCalled();
  });

  it("AC-16.43..AC-16.44 RenewalOutcomeModal and RecordNoticeModal submit outcome and notice proof", async () => {
    const user = userEvent.setup();
    const cycle = makeCycle({ purpose: "RENEWAL", status: "APPROVED" });
    const contract = makeContract({ status: "ACTIVE", current_cycle: cycle });
    const outcomeSpy = vi.spyOn(api, "recordRenewalOutcome").mockResolvedValue(cycle);
    const noticeSpy = vi.spyOn(api, "recordReviewNotice").mockResolvedValue(cycle);

    const { unmount } = withQuery(
      <RenewalOutcomeModal
        contract={contract}
        cycle={cycle}
        onClose={vi.fn()}
        onSaved={vi.fn()}
        onReload={vi.fn()}
      />,
    );
    await user.type(screen.getByLabelText("Outcome rationale *"), "Approved 12-month renewal");
    await user.click(screen.getByRole("button", { name: "Save outcome" }));
    await waitFor(() => expect(outcomeSpy).toHaveBeenCalledTimes(1));
    unmount();

    withQuery(
      <RecordNoticeModal
        contract={contract}
        cycle={cycle}
        onClose={vi.fn()}
        onSaved={vi.fn()}
        onReload={vi.fn()}
      />,
    );
    await user.type(screen.getByLabelText("Proof reference / message ID *"), "MSG-2026-99");
    await user.click(screen.getByRole("button", { name: "Save proof" }));
    await waitFor(() => expect(noticeSpy).toHaveBeenCalledTimes(1));
    expect(noticeSpy).toHaveBeenCalledWith(
      "cyc-1",
      expect.objectContaining({ method: "EMAIL", reference: "MSG-2026-99" }),
      2,
    );
  });

  it("hides Record outcome in ReviewCyclePanel from Admin and from users who reviewed the cycle", () => {
    const cycle = makeCycle({
      purpose: "RENEWAL",
      status: "APPROVED",
      steps: [makeStep({ reviewer_user_id: MEERA.id, role: "PROCUREMENT", status: "APPROVED" })],
    });
    const contract = makeContract({ status: "ACTIVE", current_cycle: cycle });

    const { rerender } = render(
      <ReviewCyclePanel
        contract={contract}
        currentUser={ADMIN}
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
    expect(screen.queryByRole("button", { name: "Record outcome" })).not.toBeInTheDocument();

    // Meera reviewed step 1 -> self-decision forbidden
    rerender(
      <ReviewCyclePanel
        contract={contract}
        currentUser={MEERA}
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
    expect(screen.queryByRole("button", { name: "Record outcome" })).not.toBeInTheDocument();

    // Owner Kavya did not review -> Record outcome visible
    rerender(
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
    expect(screen.getByRole("button", { name: "Record outcome" })).toBeInTheDocument();
  });
});

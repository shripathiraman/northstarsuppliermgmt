import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../api";
import { ApiError } from "../api";
import { AssignStepsModal } from "../components/contracts/AssignStepsModal";
import { ContractDetail } from "../components/contracts/ContractDetail";
import { EditContractModal } from "../components/contracts/EditContractModal";
import { ReviewCyclePanel } from "../components/contracts/ReviewCyclePanel";
import { UploadVersionModal } from "../components/contracts/UploadVersionModal";

const KAVYA: api.UserSummary = {
  id: "u5",
  full_name: "Kavya Rao",
  email: "kavya.rao@northstar.test",
  role: "BUSINESS_OWNER",
  department: "IT Operations",
};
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

function buildContract(overrides: Partial<api.ContractDetail> = {}): api.ContractDetail {
  return {
    id: "c1",
    contract_ref: "NS-2026-0001",
    title: "Apex IT Services – Support Renewal",
    supplier_name: "Apex IT Services",
    notice_deadline: "2027-01-30",
    days_to_notice: 63,
    bucket: "DUE_SOON",
    awaiting_me: false,
    status: "IN_REVIEW",
    supplier: {
      id: "s1",
      supplier_code: "SUP-0001",
      name: "Apex IT Services",
      country: "LU",
      category: "IT Services",
      erp_reference: null,
      contact_name: null,
      contact_email: null,
      status: "ACTIVE",
      created_at: "2026-09-01T09:00:00Z",
    },
    owner: KAVYA,
    contract_type: "SERVICES",
    start_date: "2024-04-01",
    effective_date: null,
    expiry_date: "2027-03-31",
    notice_period_days: 60,
    is_expired: false,
    value: 185000,
    currency: "EUR",
    next_action: null,
    current_version: null,
    current_version_is_approved: false,
    current_cycle: {
      id: "cyc-1",
      contract_id: "c1",
      round_no: 1,
      current_round: 1,
      purpose: "INITIAL_APPROVAL",
      status: "OPEN",
      contract_version_id: null,
      baseline_version_id: null,
      created_by: MEERA.id,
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
      version: 4,
      created_at: "2026-11-28T10:00:00Z",
      updated_at: "2026-11-28T10:00:00Z",
      round_events: [],
      steps: [
        {
          id: "a1",
          cycle_id: "cyc-1",
          reviewer_user_id: MEERA.id,
          role: "PROCUREMENT",
          sequence: 1,
          status: "APPROVED",
          due_date: null,
          checklist: null,
          decision: "APPROVE",
          decision_category: null,
          decision_reason: null,
          owner_response: null,
          responded_at: null,
          decided_at: "2026-11-28T10:00:00Z",
          delegated_from_user_id: null,
          delegated_at: null,
          is_overdue: false,
          reviewer: MEERA,
          delegated_from: null,
        },
        {
          id: "a2",
          cycle_id: "cyc-1",
          reviewer_user_id: DANIEL.id,
          role: "LEGAL",
          sequence: 2,
          status: "PENDING",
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
    category: "IT_SERVICES",
    source_reference: null,
    confidential: false,
    version: 4,
    ...overrides,
  } as api.ContractDetail;
}

function withQuery(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

beforeEach(() => {
  vi.restoreAllMocks();
  vi.spyOn(api, "fetchUserLookup").mockResolvedValue([MEERA, DANIEL, KAVYA]);
});

describe("Contract detail maintenance actions", () => {
  function renderDetail(contract: api.ContractDetail, withActions: boolean) {
    return render(
      <ContractDetail
        contract={contract}
        isLoading={false}
        isError={false}
        isNotFound={false}
        hasAnyContracts
        onViewSource={vi.fn()}
        onEdit={withActions ? vi.fn() : undefined}
        onUploadVersion={withActions ? vi.fn() : undefined}
      />,
    );
  }

  it("AC-8.43 shows Edit and Upload new version only when the user may write", () => {
    const { unmount } = renderDetail(buildContract(), true);
    expect(screen.getByRole("button", { name: "Edit" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Upload new version" })).toBeInTheDocument();
    unmount();

    renderDetail(buildContract(), false);
    expect(screen.queryByRole("button", { name: "Edit" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Upload new version" })).not.toBeInTheDocument();
  });

  it("AC-9.17 hides Upload new version on an ACTIVE contract but keeps Edit", () => {
    renderDetail(buildContract({ status: "ACTIVE" }), true);
    expect(screen.queryByRole("button", { name: "Upload new version" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Edit" })).toBeInTheDocument();
  });

  it("AC-10.27 shows Manage reviewers only for manager roles on an OPEN cycle", () => {
    const contract = buildContract();
    const { unmount } = render(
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
    expect(screen.getByRole("button", { name: /Manage reviewers/ })).toBeInTheDocument();
    unmount();
    render(
      <ReviewCyclePanel
        contract={contract}
        currentUser={DANIEL}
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
    expect(screen.queryByRole("button", { name: /Manage reviewers/ })).not.toBeInTheDocument();
  });
});

describe("EditContractModal", () => {
  function renderEdit(contract: api.ContractDetail, isAdmin = false) {
    const onSaved = vi.fn();
    const onReload = vi.fn();
    withQuery(
      <EditContractModal
        contract={contract}
        isAdmin={isAdmin}
        onClose={vi.fn()}
        onSaved={onSaved}
        onReload={onReload}
      />,
    );
    return { onSaved, onReload };
  }

  it("AC-8.44 sends only the changed fields with the contract version", async () => {
    const user = userEvent.setup();
    const contract = buildContract();
    const updateSpy = vi.spyOn(api, "updateContract").mockResolvedValue({ ...contract, title: "New title" });
    const concurrencySpy = vi.spyOn(api, "withRequestConcurrency");
    const { onSaved } = renderEdit(contract);

    const title = screen.getByLabelText("Contract title *");
    await user.clear(title);
    await user.type(title, "New title");
    await user.click(screen.getByRole("button", { name: "Save changes" }));

    await waitFor(() => expect(updateSpy).toHaveBeenCalledTimes(1));
    expect(updateSpy).toHaveBeenCalledWith("c1", { title: "New title" });
    expect(concurrencySpy.mock.calls[0][0]).toMatchObject({ ifMatch: 4 });
    expect(onSaved).toHaveBeenCalled();
  });

  it("AC-8.45 locks dates and commercial terms on an approved contract", () => {
    renderEdit(buildContract({ status: "APPROVED" }));
    expect(screen.getByLabelText("Expiry date *")).toBeDisabled();
    expect(screen.getByLabelText("Contract value")).toBeDisabled();
    expect(screen.getByLabelText("Notice period (days) *")).toBeDisabled();
    expect(screen.getByLabelText("Effective date")).not.toBeDisabled();
    expect(screen.getByLabelText("Contract title *")).not.toBeDisabled();
    expect(screen.getAllByText("Approved – change through an amendment").length).toBeGreaterThan(0);
  });

  it("AC-8.46 only an Admin can untick Confidential", () => {
    const { unmount } = withQuery(
      <EditContractModal
        contract={buildContract({ confidential: true })}
        isAdmin={false}
        onClose={vi.fn()}
        onSaved={vi.fn()}
        onReload={vi.fn()}
      />,
    );
    expect(screen.getByLabelText(/Confidential/)).toBeDisabled();
    expect(screen.getByText("Only an Admin can remove the confidential flag.")).toBeInTheDocument();
    unmount();

    renderEdit(buildContract({ confidential: true }), true);
    expect(screen.getByLabelText(/Confidential/)).not.toBeDisabled();
  });

  it("AC-8.47 asks for confirmation before resetting completed reviews", async () => {
    const user = userEvent.setup();
    const contract = buildContract();
    const updateSpy = vi.spyOn(api, "updateContract").mockResolvedValue(contract);
    renderEdit(contract);

    fireEvent.change(screen.getByLabelText("Expiry date *"), { target: { value: "2027-04-30" } });
    await user.click(screen.getByRole("button", { name: "Save changes" }));

    expect(updateSpy).not.toHaveBeenCalled();
    expect(screen.getByText(/Saving resets 1 completed review to/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Confirm and save" }));
    await waitFor(() => expect(updateSpy).toHaveBeenCalledWith("c1", { expiry_date: "2027-04-30" }));
  });

  it("AC-8.48 shows a reload prompt on a stale version and keeps the typed values", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "updateContract").mockRejectedValue(
      new ApiError(409, "STALE_CONTRACT_VERSION", "Contract was modified by another user.", []),
    );
    const { onReload } = renderEdit(buildContract());

    const title = screen.getByLabelText("Contract title *");
    await user.clear(title);
    await user.type(title, "My edit");
    await user.click(screen.getByRole("button", { name: "Save changes" }));

    expect(
      await screen.findByText("This contract was changed by someone else. Reload to see the latest version."),
    ).toBeInTheDocument();
    expect(title).toHaveValue("My edit");
    await user.click(screen.getByRole("button", { name: "Reload" }));
    expect(onReload).toHaveBeenCalled();
  });

  it("AC-8.49 blocks saving with an invalid date range and sends nothing", async () => {
    const user = userEvent.setup();
    const updateSpy = vi.spyOn(api, "updateContract");
    renderEdit(buildContract());

    fireEvent.change(screen.getByLabelText("Expiry date *"), { target: { value: "2024-01-01" } });
    await user.click(screen.getByRole("button", { name: "Save changes" }));

    expect(updateSpy).not.toHaveBeenCalled();
    expect(screen.getByText("Expiry date must be after start date.")).toBeInTheDocument();
  });
});

describe("UploadVersionModal", () => {
  function pdf(name = "renewal_v4.pdf", size = 2048) {
    return new File([new Uint8Array(size)], name, { type: "application/pdf" });
  }

  it("AC-9.18 warns that completed reviews reset before uploading", async () => {
    const user = userEvent.setup();
    const uploadSpy = vi.spyOn(api, "uploadContractVersion").mockResolvedValue({
      id: "v4",
    } as api.ContractVersion);
    const onUploaded = vi.fn();
    withQuery(<UploadVersionModal contract={buildContract()} onClose={vi.fn()} onUploaded={onUploaded} />);

    await user.upload(screen.getByLabelText("Contract document (PDF or DOCX, max 20 MB)"), pdf());
    await user.click(screen.getByRole("button", { name: "Upload new version" }));

    expect(uploadSpy).not.toHaveBeenCalled();
    expect(screen.getByText(/resets 1 completed review/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Confirm upload" }));
    await waitFor(() =>
      expect(uploadSpy).toHaveBeenCalledWith("c1", expect.objectContaining({ version_status: "DRAFT" })),
    );
    expect(onUploaded).toHaveBeenCalled();
  });

  it("AC-9.19 uploads straight away when no review would be reset", async () => {
    const user = userEvent.setup();
    const uploadSpy = vi.spyOn(api, "uploadContractVersion").mockResolvedValue({ id: "v2" } as api.ContractVersion);
    const contract = buildContract({ current_cycle: null });
    withQuery(<UploadVersionModal contract={contract} onClose={vi.fn()} onUploaded={vi.fn()} />);

    await user.upload(screen.getByLabelText("Contract document (PDF or DOCX, max 20 MB)"), pdf());
    await user.click(screen.getByRole("button", { name: "Upload new version" }));
    await waitFor(() => expect(uploadSpy).toHaveBeenCalledTimes(1));
  });

  it("AC-9.20 rejects an empty file with the wizard message", async () => {
    const uploadSpy = vi.spyOn(api, "uploadContractVersion");
    withQuery(<UploadVersionModal contract={buildContract()} onClose={vi.fn()} onUploaded={vi.fn()} />);

    fireEvent.change(screen.getByLabelText("Contract document (PDF or DOCX, max 20 MB)"), {
      target: { files: [pdf("empty.pdf", 0)] },
    });
    expect(await screen.findByText("Selected file is empty (0 bytes).")).toBeInTheDocument();
    expect(uploadSpy).not.toHaveBeenCalled();
  });
});

describe("AssignStepsModal", () => {
  it("AC-10.29 does not offer the contract owner as a reviewer", async () => {
    const user = userEvent.setup();
    const contract = buildContract();
    if (!contract.current_cycle) throw new Error("missing cycle");
    withQuery(
      <AssignStepsModal
        contract={contract}
        cycle={contract.current_cycle}
        onClose={vi.fn()}
        onSaved={vi.fn()}
        onReload={vi.fn()}
      />,
    );
    await waitFor(() => expect(api.fetchUserLookup).toHaveBeenCalled());

    await user.click(screen.getByRole("button", { name: "Add step" }));
    const userSelects = screen.getAllByLabelText("Reviewer");
    const lastSelect = userSelects[userSelects.length - 1];
    expect(within(lastSelect).queryByRole("option", { name: /Kavya Rao/ })).not.toBeInTheDocument();
  });

  it("AC-10.30 saving steps sends sequence and If-Match header", async () => {
    const user = userEvent.setup();
    const contract = buildContract();
    if (!contract.current_cycle) throw new Error("missing cycle");
    const saveSpy = vi.spyOn(api, "assignReviewSteps").mockResolvedValue(contract.current_cycle);
    const concurrencySpy = vi.spyOn(api, "withRequestConcurrency");
    const onSaved = vi.fn();
    withQuery(
      <AssignStepsModal
        contract={contract}
        cycle={contract.current_cycle}
        onClose={vi.fn()}
        onSaved={onSaved}
        onReload={vi.fn()}
      />,
    );
    await waitFor(() => expect(screen.getAllByLabelText("Reviewer")[0]).toHaveValue(MEERA.id));
    await waitFor(() => expect(screen.getAllByLabelText("Reviewer")[1]).toHaveValue(DANIEL.id));

    await user.click(screen.getByRole("button", { name: "Save reviewers" }));
    await waitFor(() => expect(saveSpy).toHaveBeenCalledTimes(1));
    expect(saveSpy).toHaveBeenCalledWith(
      "cyc-1",
      [
        expect.objectContaining({ reviewer_user_id: MEERA.id, sequence: 1 }),
        expect.objectContaining({ reviewer_user_id: DANIEL.id, sequence: 2 }),
      ],
      4,
    );
    expect(concurrencySpy.mock.calls[0][0]).toMatchObject({ ifMatch: 4 });
    expect(onSaved).toHaveBeenCalled();
  });

  it("AC-10.31 shows the server message on step assignment error", async () => {
    const user = userEvent.setup();
    const contract = buildContract();
    if (!contract.current_cycle) throw new Error("missing cycle");
    vi.spyOn(api, "assignReviewSteps").mockRejectedValue(
      new ApiError(422, "REQUIRED_ROLE_MISSING", "FINANCE reviewer must be assigned.", []),
    );
    withQuery(
      <AssignStepsModal
        contract={contract}
        cycle={contract.current_cycle}
        onClose={vi.fn()}
        onSaved={vi.fn()}
        onReload={vi.fn()}
      />,
    );
    await waitFor(() => expect(screen.getAllByLabelText("Reviewer")[0]).toHaveValue(MEERA.id));
    await waitFor(() => expect(screen.getAllByLabelText("Reviewer")[1]).toHaveValue(DANIEL.id));

    await user.click(screen.getByRole("button", { name: "Save reviewers" }));
    expect(await screen.findByText("FINANCE reviewer must be assigned.")).toBeInTheDocument();
  });
});


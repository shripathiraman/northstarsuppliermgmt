import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../api";
import { ApiError } from "../api";
import { ContractDetail } from "../components/contracts/ContractDetail";
import { ContractList } from "../components/contracts/ContractList";
import { CreateContractWizard } from "../components/contracts/CreateContractWizard";
import { QuickSupplierModal } from "../components/suppliers/QuickSupplierModal";
import { SuppliersView } from "../components/suppliers/SuppliersView";

const KAVYA: api.UserSummary = {
  id: "u5",
  full_name: "Kavya Rao",
  email: "kavya.rao@northstar.test",
  role: "BUSINESS_OWNER",
  department: "IT Operations",
};
const DANIEL: api.UserSummary = {
  id: "u2",
  full_name: "Daniel Weber",
  email: "daniel.weber@northstar.test",
  role: "LEGAL",
  department: "Legal",
};

const APEX: api.Supplier = {
  id: "s1",
  supplier_code: "SUP-0001",
  name: "Apex IT Services",
  country: "LU",
  category: "IT Services",
  erp_reference: "ERP-VEND-10421",
  contact_name: null,
  contact_email: null,
  status: "ACTIVE",
  erp_verified: true,
  created_at: "2026-09-01T09:00:00Z",
};

function buildContract(overrides: Partial<api.ContractDetail> = {}): api.ContractDetail {
  return {
    id: "c9",
    contract_ref: "NS-2026-0009",
    title: "Apex hardware refresh",
    supplier_name: "Apex IT Services",
    notice_deadline: "2027-11-01",
    days_to_notice: 338,
    bucket: null,
    awaiting_me: false,
    status: "DRAFT",
    supplier: APEX,
    owner: KAVYA,
    contract_type: "SUPPLY",
    start_date: "2026-01-01",
    effective_date: null,
    expiry_date: "2027-12-31",
    notice_period_days: 60,
    is_expired: false,
    value: null,
    currency: null,
    next_action: null,
    current_version: null,
    current_version_is_approved: false,
    approvals: [],
    category: "EQUIPMENT",
    source_reference: null,
    confidential: false,
    setup_incomplete: true,
    version: 1,
    ...overrides,
  } as api.ContractDetail;
}

function withQuery(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

beforeEach(() => {
  vi.restoreAllMocks();
  vi.spyOn(api, "fetchSuppliers").mockResolvedValue({ items: [APEX], page: 1, size: 100, total: 1 });
  vi.spyOn(api, "fetchUserLookup").mockResolvedValue([DANIEL, KAVYA]);
  vi.spyOn(api, "fetchDuplicateCandidates").mockResolvedValue([]);
});

async function fillStep1(user: ReturnType<typeof userEvent.setup>) {
  await waitFor(() => expect(api.fetchSuppliers).toHaveBeenCalled());
  await user.type(screen.getByLabelText("Contract title *"), "Apex hardware refresh");
  await user.click(screen.getByLabelText("Supplier (active) *"));
  await user.click(await screen.findByRole("option", { name: /Apex IT Services/ }));
  await user.click(screen.getByLabelText("Contract owner *"));
  await user.click(await screen.findByRole("option", { name: /Kavya Rao/ }));
  await user.type(screen.getByLabelText("Start date *"), "2026-01-01");
  await user.type(screen.getByLabelText("Expiry date *"), "2027-12-31");
}

describe("Resume unfinished contract", () => {
  it("AC-8.58 shows Continue setup only for an incomplete contract", () => {
    const { unmount } = render(
      <ContractDetail
        contract={buildContract()}
        isLoading={false}
        isError={false}
        isNotFound={false}
        hasAnyContracts
        onViewSource={vi.fn()}
        onContinueSetup={vi.fn()}
      />,
    );
    expect(screen.getByRole("button", { name: "Continue setup" })).toBeInTheDocument();
    unmount();

    render(
      <ContractDetail
        contract={buildContract({ setup_incomplete: false })}
        isLoading={false}
        isError={false}
        isNotFound={false}
        hasAnyContracts
        onViewSource={vi.fn()}
        onContinueSetup={vi.fn()}
      />,
    );
    expect(screen.queryByRole("button", { name: "Continue setup" })).not.toBeInTheDocument();
  });

  it("AC-8.59 marks incomplete contracts in the list", () => {
    render(
      <ContractList
        items={[{ ...buildContract(), setup_incomplete: true }]}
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
      />,
    );
    expect(screen.getByText("Setup incomplete")).toBeInTheDocument();
  });

  it("AC-8.60 resuming without a document opens the upload step with no Back to step 1", async () => {
    withQuery(
      <CreateContractWizard onCancel={vi.fn()} onComplete={vi.fn()} resumeContract={buildContract()} />,
    );
    expect(
      await screen.findByRole("button", { name: "Upload & Continue to Approvers" }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Back" })).not.toBeInTheDocument();
  });

  it("AC-8.61 resuming with a document opens the approvers step with existing approvers", async () => {
    const contract = buildContract({
      current_version: {
        id: "v1",
        version_no: 1,
        version_status: "DRAFT",
        file_name: "a.pdf",
        mime_type: "application/pdf",
        size_bytes: 10,
        sha256: "x",
        note: null,
        uploaded_by: KAVYA,
        uploaded_at: "2026-11-28T10:00:00Z",
      } as api.ContractVersion,
      current_cycle: {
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
        version: 1,
        created_at: "2026-11-28T10:00:00Z",
        updated_at: "2026-11-28T10:00:00Z",
        round_events: [],
        steps: [
          {
            id: "a7",
            cycle_id: "cyc-1",
            reviewer_user_id: DANIEL.id,
            role: "LEGAL",
            sequence: 1,
            status: "PENDING",
            due_date: null,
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
    });
    withQuery(<CreateContractWizard onCancel={vi.fn()} onComplete={vi.fn()} resumeContract={contract} />);

    expect(
      await screen.findByRole("button", { name: /Save Approvers & Open in Workspace/ }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Back" })).toBeInTheDocument();
    await waitFor(() => expect(screen.getAllByLabelText("Approver")[0]).toHaveValue("Daniel Weber (Legal)"));
  });

  it("AC-8.62 going Back to step 1 and saving again updates the contract instead of creating another", async () => {
    const user = userEvent.setup();
    const created = buildContract();
    const createSpy = vi.spyOn(api, "createContract").mockResolvedValue(created);
    const updateSpy = vi
      .spyOn(api, "updateContract")
      .mockResolvedValue({ ...created, title: "Apex hardware refresh v2", version: 2 });
    withQuery(<CreateContractWizard onCancel={vi.fn()} onComplete={vi.fn()} />);

    await fillStep1(user);
    await user.click(screen.getByRole("button", { name: "Save & Continue to Document" }));
    await screen.findByRole("button", { name: "Upload & Continue to Approvers" });

    await user.click(screen.getByRole("button", { name: "Back" }));
    const title = await screen.findByLabelText("Contract title *");
    await user.clear(title);
    await user.type(title, "Apex hardware refresh v2");
    await user.click(screen.getByRole("button", { name: "Save changes & Continue to Document" }));

    await screen.findByRole("button", { name: "Upload & Continue to Approvers" });
    expect(createSpy).toHaveBeenCalledTimes(1);
    expect(updateSpy).toHaveBeenCalledTimes(1);
    expect(updateSpy).toHaveBeenCalledWith(
      "c9",
      expect.objectContaining({ title: "Apex hardware refresh v2" }),
    );
  });
});

describe("Duplicate warning", () => {
  it("AC-8.63 warns about a possible duplicate and requires an acknowledgement", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "fetchDuplicateCandidates").mockImplementation(({ title }) =>
      Promise.resolve(
        title
          ? [
              {
                id: "c1",
                contract_ref: "NS-2026-0001",
                title: "Apex IT Services – Support Renewal",
                contract_type: "SERVICES",
                status: "IN_REVIEW",
                expiry_date: "2027-03-31",
              },
            ]
          : [],
      ),
    );
    const createSpy = vi.spyOn(api, "createContract").mockResolvedValue(buildContract());
    withQuery(<CreateContractWizard onCancel={vi.fn()} onComplete={vi.fn()} />);

    await fillStep1(user);
    expect(await screen.findByText(/Possible duplicate/)).toBeInTheDocument();
    expect(screen.getByText(/NS-2026-0001 · Apex IT Services – Support Renewal/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Save & Continue to Document" }));
    expect(createSpy).not.toHaveBeenCalled();
    expect(screen.getByText(/Confirm it is not a duplicate/)).toBeInTheDocument();

    await user.click(screen.getByLabelText(/This is not a duplicate/));
    await waitFor(() => expect(screen.getByLabelText(/This is not a duplicate/)).toBeChecked());
    await user.click(screen.getByRole("button", { name: "Save & Continue to Document" }));
    await waitFor(() =>
      expect(createSpy).toHaveBeenCalledWith(expect.objectContaining({ duplicate_acknowledged: true })),
    );
  });

  it("AC-8.64 sends no acknowledgement when there is no possible duplicate", async () => {
    const user = userEvent.setup();
    const createSpy = vi.spyOn(api, "createContract").mockResolvedValue(buildContract());
    withQuery(<CreateContractWizard onCancel={vi.fn()} onComplete={vi.fn()} />);

    await fillStep1(user);
    await user.click(screen.getByRole("button", { name: "Save & Continue to Document" }));
    await waitFor(() => expect(createSpy).toHaveBeenCalledTimes(1));
    expect(createSpy.mock.calls[0][0]).not.toHaveProperty("duplicate_acknowledged");
    expect(screen.queryByText(/Possible duplicate/)).not.toBeInTheDocument();
  });
});

describe("Simulated ERP supplier lookup", () => {
  const QUANTIS: api.ErpSupplier = {
    erp_reference: "ERP-VEND-10503",
    name: "Quantis Consulting",
    country: "DE",
    category: "Consulting",
    contact_name: "Mira Hoffmann",
    contact_email: "engagements@quantis.test",
    already_registered: false,
    supplier_code: null,
  };

  it("AC-7.29 fills the supplier form from an ERP record", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "searchErpSuppliers").mockResolvedValue([
      QUANTIS,
      { ...QUANTIS, erp_reference: "ERP-VEND-10421", name: "Apex IT Services", already_registered: true, supplier_code: "SUP-0001" },
    ]);
    withQuery(<QuickSupplierModal onClose={vi.fn()} onSaved={vi.fn()} />);

    await user.type(screen.getByLabelText("Search ERP by supplier name or ERP reference"), "qu");
    await user.click(screen.getByRole("button", { name: "Search ERP" }));

    expect(await screen.findByRole("button", { name: /Already registered as SUP-0001/ })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: /Quantis Consulting/ }));

    expect(screen.getByLabelText("Supplier name *")).toHaveValue("Quantis Consulting");
    expect(screen.getByLabelText("ERP reference")).toHaveValue("ERP-VEND-10503");
    expect(screen.getByText(/From ERP \(simulated\)/)).toBeInTheDocument();
  });

  it("AC-7.30 shows the ERP outage with Retry and still allows manual entry", async () => {
    const user = userEvent.setup();
    const searchSpy = vi
      .spyOn(api, "searchErpSuppliers")
      .mockRejectedValueOnce(
        new ApiError(503, "ERP_UNAVAILABLE", "The ERP supplier service is unavailable (simulated). Try again shortly.", []),
      )
      .mockResolvedValueOnce([QUANTIS]);
    withQuery(<QuickSupplierModal onClose={vi.fn()} onSaved={vi.fn()} />);

    await user.click(screen.getByRole("button", { name: "Search ERP" }));
    expect(await screen.findByText(/ERP supplier service is unavailable/)).toBeInTheDocument();
    expect(screen.getByText(/it will be marked Unverified/)).toBeInTheDocument();
    expect(screen.getByLabelText("Supplier name *")).not.toBeDisabled();

    await user.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(searchSpy).toHaveBeenCalledTimes(2));
    expect(await screen.findByRole("button", { name: /Quantis Consulting/ })).toBeInTheDocument();
  });

  it("AC-7.31 labels suppliers without an ERP reference as Unverified", async () => {
    vi.spyOn(api, "fetchSuppliers").mockResolvedValue({
      items: [{ ...APEX, id: "s9", supplier_code: "SUP-0009", name: "Local Plumbing Sarl", erp_reference: null, erp_verified: false }],
      page: 1,
      size: 25,
      total: 1,
    });
    withQuery(<SuppliersView canWrite />);
    expect(await screen.findByText("Unverified")).toBeInTheDocument();
  });
});


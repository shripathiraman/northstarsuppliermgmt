import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../api";
import { CreateContractWizard } from "../components/contracts/CreateContractWizard";

function renderWizard(props: { canSetConfidential?: boolean } = {}) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <CreateContractWizard
        onCancel={vi.fn()}
        onComplete={vi.fn()}
        canSetConfidential={props.canSetConfidential}
      />
    </QueryClientProvider>,
  );
}

describe("CreateContractWizard dropdown filtering and validation", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, "fetchDuplicateCandidates").mockResolvedValue([]);
    vi.spyOn(api, "fetchSuppliers").mockResolvedValue({
      items: [
        {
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
        {
          id: "s2",
          supplier_code: "SUP-0002",
          name: "Orbit Logistics",
          country: "BE",
          category: "Logistics",
          erp_reference: null,
          contact_name: null,
          contact_email: null,
          status: "ACTIVE",
          created_at: "2026-09-02T09:00:00Z",
        },
      ],
      page: 1,
      size: 100,
      total: 2,
    });
    vi.spyOn(api, "fetchUsers").mockResolvedValue([
      {
        id: "u2",
        full_name: "Daniel Weber",
        email: "daniel.weber@northstar.test",
        role: "LEGAL",
        department: "Legal",
      },
      {
        id: "u5",
        full_name: "Kavya Rao",
        email: "kavya.rao@northstar.test",
        role: "BUSINESS_OWNER",
        department: "IT Operations",
      },
    ]);
  });

  it("shows an inline error when expiry date is on or before start date and blocks submission", async () => {
    const user = userEvent.setup();
    const createSpy = vi.spyOn(api, "createContract");

    renderWizard();

    await waitFor(() => expect(api.fetchSuppliers).toHaveBeenCalled());
    await waitFor(() => expect(api.fetchUsers).toHaveBeenCalled());

    await user.type(screen.getByLabelText("Contract title *"), "Test Date Check");

    const supplierInput = screen.getByLabelText("Supplier (active) *");
    await user.click(supplierInput);
    await user.type(supplierInput, "Apex");
    await user.click(screen.getByRole("option", { name: /Apex IT Services/ }));

    const ownerInput = screen.getByLabelText("Contract owner *");
    await user.click(ownerInput);
    await user.type(ownerInput, "Kavya");
    await user.click(screen.getByRole("option", { name: /Kavya Rao/ }));

    const startInput = screen.getByLabelText("Start date *");
    const expiryInput = screen.getByLabelText("Expiry date *");

    await user.type(startInput, "2027-05-01");
    await user.type(expiryInput, "2027-04-01");

    expect(expiryInput).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Expiry date must be after start date.",
    );

    await user.click(
      screen.getByRole("button", { name: "Save & Continue to Document" }),
    );
    expect(createSpy).not.toHaveBeenCalled();
    expect(screen.getAllByRole("alert").length).toBeGreaterThanOrEqual(1);
  });

  it("filters all dropdown fields dynamically across Step 1, Step 2, and Step 3 as the user types", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "createContract").mockResolvedValueOnce({
      id: "c99",
      contract_ref: "NS-2026-0099",
      title: "Orbit SLA",
      supplier_name: "Orbit Logistics",
      notice_deadline: "2027-02-01",
      days_to_notice: 65,
      bucket: "DUE_SOON",
      awaiting_me: false,
      status: "IN_REVIEW",
      supplier: {
        id: "s2",
        supplier_code: "SUP-0002",
        name: "Orbit Logistics",
        country: "BE",
        category: "Logistics",
        erp_reference: null,
        contact_name: null,
        contact_email: null,
        status: "ACTIVE",
        created_at: "2026-09-02T09:00:00Z",
      },
      owner: {
        id: "u5",
        full_name: "Kavya Rao",
        email: "kavya.rao@northstar.test",
        role: "BUSINESS_OWNER",
        department: "IT Operations",
      },
      contract_type: "SLA",
      start_date: "2026-01-01",
      expiry_date: "2027-04-02",
      notice_period_days: 60,
      is_expired: false,
      value: null,
      currency: null,
      next_action: null,
      current_version: null,
      current_version_is_approved: false,
      approvals: [],
    });

    renderWizard();
    await waitFor(() => expect(api.fetchSuppliers).toHaveBeenCalled());
    await waitFor(() => expect(api.fetchUsers).toHaveBeenCalled());

    await user.type(screen.getByLabelText("Contract title *"), "Orbit SLA");

    // Supplier dropdown filters by name/code/country
    const supplierInput = screen.getByLabelText("Supplier (active) *");
    await user.click(supplierInput);
    const supplierListbox = screen.getByRole("listbox", { name: "Active suppliers" });
    expect(within(supplierListbox).getAllByRole("option")).toHaveLength(2);
    await user.type(supplierInput, "Orbit");
    expect(within(supplierListbox).getByRole("option", { name: /Orbit Logistics/ })).toBeInTheDocument();
    expect(within(supplierListbox).queryByRole("option", { name: /Apex IT Services/ })).not.toBeInTheDocument();
    await user.click(within(supplierListbox).getByRole("option", { name: /Orbit Logistics/ }));

    // Contract owner dropdown filters by user name or role
    const ownerInput = screen.getByLabelText("Contract owner *");
    await user.click(ownerInput);
    const ownerListbox = screen.getByRole("listbox", { name: "Contract owners" });
    await user.type(ownerInput, "Kavya");
    expect(within(ownerListbox).getByRole("option", { name: /Kavya Rao/ })).toBeInTheDocument();
    expect(within(ownerListbox).queryByRole("option", { name: /Daniel Weber/ })).not.toBeInTheDocument();
    await user.click(within(ownerListbox).getByRole("option", { name: /Kavya Rao/ }));

    // Contract type dropdown filters as user types
    const typeInput = screen.getByLabelText("Contract type *");
    await user.clear(typeInput);
    await user.type(typeInput, "SL");
    const typeListbox = screen.getByRole("listbox", { name: "Contract types" });
    expect(within(typeListbox).getByRole("option", { name: "SLA" })).toBeInTheDocument();
    expect(within(typeListbox).queryByRole("option", { name: "Services" })).not.toBeInTheDocument();
    await user.click(within(typeListbox).getByRole("option", { name: "SLA" }));

    // Initial status dropdown filters as user types
    const statusInput = screen.getByLabelText("Initial status");
    await user.clear(statusInput);
    await user.type(statusInput, "review");
    const statusListbox = screen.getByRole("listbox", { name: "Initial statuses" });
    expect(within(statusListbox).getByRole("option", { name: "In review" })).toBeInTheDocument();
    expect(within(statusListbox).queryByRole("option", { name: "Draft" })).not.toBeInTheDocument();
    await user.click(within(statusListbox).getByRole("option", { name: "In review" }));

    // Next action owner dropdown filters as user types and displays user role like Contract owner
    const nextOwnerInput = screen.getByLabelText("Next action owner");
    await user.clear(nextOwnerInput);
    await user.type(nextOwnerInput, "Daniel");
    const nextOwnerListbox = screen.getByRole("listbox", { name: "Next action owners" });
    expect(within(nextOwnerListbox).getByRole("option", { name: "Daniel Weber (Legal)" })).toBeInTheDocument();
    expect(within(nextOwnerListbox).queryByRole("option", { name: "None" })).not.toBeInTheDocument();
    await user.click(within(nextOwnerListbox).getByRole("option", { name: "Daniel Weber (Legal)" }));
    expect(nextOwnerInput).toHaveValue("Daniel Weber (Legal)");

    await user.type(screen.getByLabelText("Start date *"), "2026-01-01");
    await user.type(screen.getByLabelText("Expiry date *"), "2027-04-02");
    await user.click(screen.getByRole("button", { name: "Save & Continue to Document" }));

    // Step 2: Version status dropdown filters as user types
    const versionStatusInput = await screen.findByLabelText("Version status");
    await user.clear(versionStatusInput);
    await user.type(versionStatusInput, "Draft");
    const versionListbox = screen.getByRole("listbox", { name: "Version statuses" });
    expect(within(versionListbox).getByRole("option", { name: /DRAFT/ })).toBeInTheDocument();
    expect(within(versionListbox).queryByRole("option", { name: /APPROVED/ })).not.toBeInTheDocument();
    await user.click(within(versionListbox).getByRole("option", { name: /DRAFT/ }));

    // Skip to Step 3: Role, Approver, Status dropdowns filter as user types
    await user.click(screen.getByRole("button", { name: "Skip for now" }));

    const roleInput = await screen.findByLabelText("Role");
    await user.clear(roleInput);
    await user.type(roleInput, "Leg");
    const roleListbox = screen.getByRole("listbox", { name: "Approver 1 roles" });
    expect(within(roleListbox).getByRole("option", { name: "Legal" })).toBeInTheDocument();
    expect(within(roleListbox).queryByRole("option", { name: "Finance" })).not.toBeInTheDocument();
    await user.click(within(roleListbox).getByRole("option", { name: "Legal" }));

    const approverInput = screen.getByLabelText("Approver");
    await user.click(approverInput);
    await user.type(approverInput, "Daniel");
    const approverListbox = screen.getByRole("listbox", { name: "Approver 1 users" });
    expect(within(approverListbox).getByRole("option", { name: /Daniel Weber/ })).toBeInTheDocument();
    await user.click(within(approverListbox).getByRole("option", { name: /Daniel Weber/ }));

    const approverStatusInput = screen.getByLabelText("Status");
    await user.click(approverStatusInput);
    const approverStatusListbox = screen.getByRole("listbox", { name: "Approver 1 statuses" });
    expect(within(approverStatusListbox).queryByRole("option", { name: "Done" })).not.toBeInTheDocument();
    await user.clear(approverStatusInput);
    await user.type(approverStatusInput, "review");
    expect(within(approverStatusListbox).getByRole("option", { name: "In review" })).toBeInTheDocument();
    expect(within(approverStatusListbox).queryByRole("option", { name: "Pending" })).not.toBeInTheDocument();
    await user.click(within(approverStatusListbox).getByRole("option", { name: "In review" }));
  });

  it("displays inline errors on mandatory Contract Creation fields when entered and left blank", async () => {
    const user = userEvent.setup();
    renderWizard();
    await waitFor(() => expect(api.fetchSuppliers).toHaveBeenCalled());
    await waitFor(() => expect(api.fetchUsers).toHaveBeenCalled());

    const titleInput = screen.getByLabelText("Contract title *");
    const supplierInput = screen.getByLabelText("Supplier (active) *");
    const ownerInput = screen.getByLabelText("Contract owner *");
    const startInput = screen.getByLabelText("Start date *");
    const expiryInput = screen.getByLabelText("Expiry date *");
    const noticeInput = screen.getByLabelText("Notice period (days) *");

    await user.click(titleInput);
    await user.tab();
    expect(titleInput).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Contract title is required.")).toBeInTheDocument();

    await user.click(supplierInput);
    await user.click(ownerInput);
    expect(supplierInput).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Please select an active supplier.")).toBeInTheDocument();

    await user.click(startInput);
    expect(ownerInput).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Please select a contract owner.")).toBeInTheDocument();

    await user.click(expiryInput);
    expect(startInput).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Start date is required.")).toBeInTheDocument();

    await user.click(noticeInput);
    expect(expiryInput).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Expiry date is required.")).toBeInTheDocument();

    await user.clear(noticeInput);
    await user.tab();
    expect(noticeInput).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Notice period (days) is required.")).toBeInTheDocument();
  });

  it("supports drag and drop of PDF/DOCX documents on Step 2 and rejects unsupported files", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "createContract").mockResolvedValueOnce({
      id: "c99",
      contract_ref: "NS-2026-0099",
      title: "Drag Drop Agreement",
      supplier_name: "Apex IT Services",
      notice_deadline: "2027-02-01",
      days_to_notice: 65,
      bucket: "DUE_SOON",
      awaiting_me: false,
      status: "DRAFT",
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
      owner: {
        id: "u5",
        full_name: "Kavya Rao",
        email: "kavya.rao@northstar.test",
        role: "BUSINESS_OWNER",
        department: "IT Operations",
      },
      contract_type: "SERVICES",
      start_date: "2026-01-01",
      expiry_date: "2027-04-02",
      notice_period_days: 60,
      is_expired: false,
      value: null,
      currency: null,
      next_action: null,
      current_version: null,
      current_version_is_approved: false,
      approvals: [],
    });
    const uploadSpy = vi
      .spyOn(api, "uploadContractVersion")
      .mockResolvedValueOnce({
        id: "v1",
        version_no: 1,
        version_status: "DRAFT",
        file_name: "contract.pdf",
        mime_type: "application/pdf",
        size_bytes: 128,
        sha256: "abc",
        note: null,
        uploaded_by: {
          id: "u5",
          full_name: "Kavya Rao",
          email: "kavya.rao@northstar.test",
          role: "BUSINESS_OWNER",
          department: "IT Operations",
        },
        uploaded_at: "2026-11-28T10:00:00Z",
      });

    renderWizard();
    await waitFor(() => expect(api.fetchSuppliers).toHaveBeenCalled());
    await waitFor(() => expect(api.fetchUsers).toHaveBeenCalled());

    await user.type(screen.getByLabelText("Contract title *"), "Drag Drop Agreement");
    const supplierInput = screen.getByLabelText("Supplier (active) *");
    await user.click(supplierInput);
    await user.click(screen.getByRole("option", { name: /Apex IT Services/ }));
    const ownerInput = screen.getByLabelText("Contract owner *");
    await user.click(ownerInput);
    await user.click(screen.getByRole("option", { name: /Kavya Rao/ }));
    await user.type(screen.getByLabelText("Start date *"), "2026-01-01");
    await user.type(screen.getByLabelText("Expiry date *"), "2027-04-02");
    await user.click(screen.getByRole("button", { name: "Save & Continue to Document" }));

    const dropzone = await screen.findByLabelText("Contract document drop zone");
    expect(
      within(dropzone).getByText("Drag and drop a PDF or DOCX file here, or choose a file"),
    ).toBeInTheDocument();

    // Unsupported file type shows error on drop
    const badFile = new File(["binary"], "malware.exe", { type: "application/x-msdownload" });
    fireEvent.dragEnter(dropzone, { dataTransfer: { files: [badFile] } });
    expect(
      within(dropzone).getByText("Drop PDF or DOCX file here to attach"),
    ).toBeInTheDocument();
    fireEvent.drop(dropzone, { dataTransfer: { files: [badFile] } });
    expect(screen.getByRole("alert")).toHaveTextContent("Only PDF or DOCX files are supported.");

    // Valid PDF file attaches and uploads cleanly
    const pdfFile = new File(["%PDF-1.4 content"], "contract.pdf", { type: "application/pdf" });
    fireEvent.drop(dropzone, { dataTransfer: { files: [pdfFile] } });
    expect(await screen.findByText(/Selected: contract\.pdf/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Upload & Continue to Approvers" }));
    await waitFor(() =>
      expect(uploadSpy).toHaveBeenCalledWith("c99", {
        file: pdfFile,
        version_status: "DRAFT",
        note: undefined,
      }),
    );
  });
  it("pre-fills the contract category from the supplier and sends category and source location", async () => {
    const user = userEvent.setup();
    const createSpy = vi.spyOn(api, "createContract").mockRejectedValueOnce(
      new Error("stop after payload check"),
    );

    renderWizard();
    await waitFor(() => expect(api.fetchSuppliers).toHaveBeenCalled());
    await waitFor(() => expect(api.fetchUsers).toHaveBeenCalled());

    await user.type(screen.getByLabelText("Contract title *"), "Orbit Courier SLA");
    await user.click(screen.getByLabelText("Supplier (active) *"));
    await user.click(screen.getByRole("option", { name: /Orbit Logistics/ }));
    expect(screen.getByLabelText("Contract category *")).toHaveValue("Logistics");

    await user.click(screen.getByLabelText("Contract owner *"));
    await user.click(screen.getByRole("option", { name: /Kavya Rao/ }));
    await user.type(screen.getByLabelText("Start date *"), "2026-01-01");
    await user.type(screen.getByLabelText("Expiry date *"), "2027-12-31");

    // An http:// or space-containing location is rejected before any request
    const sourceInput = screen.getByLabelText("Legacy location (SharePoint, reference only)");
    await user.type(sourceInput, "http://northstar.sharepoint.com/contracts");
    await user.click(screen.getByRole("button", { name: "Save & Continue to Document" }));
    expect(createSpy).not.toHaveBeenCalled();
    expect(sourceInput).toHaveAttribute("aria-invalid", "true");
    expect(
      screen.getByText("Legacy location must be an https:// link without spaces."),
    ).toBeInTheDocument();

    await user.clear(sourceInput);
    await user.type(sourceInput, "https://northstar.sharepoint.com/contracts/orbit");
    await user.click(screen.getByRole("button", { name: "Save & Continue to Document" }));

    await waitFor(() => expect(createSpy).toHaveBeenCalledTimes(1));
    expect(createSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        category: "LOGISTICS",
        source_reference: "https://northstar.sharepoint.com/contracts/orbit",
      }),
    );
  });

  it("keeps a manually chosen category when the supplier changes", async () => {
    const user = userEvent.setup();
    renderWizard();
    await waitFor(() => expect(api.fetchSuppliers).toHaveBeenCalled());

    await user.click(screen.getByLabelText("Contract category *"));
    await user.click(screen.getByRole("option", { name: "Consulting" }));

    await user.click(screen.getByLabelText("Supplier (active) *"));
    await user.click(screen.getByRole("option", { name: /Apex IT Services/ }));

    expect(screen.getByLabelText("Contract category *")).toHaveValue("Consulting");
  });

  it("blocks submission when no category is chosen", async () => {
    const user = userEvent.setup();
    const createSpy = vi.spyOn(api, "createContract");
    renderWizard();
    await waitFor(() => expect(api.fetchSuppliers).toHaveBeenCalled());

    await user.click(screen.getByRole("button", { name: "Save & Continue to Document" }));

    expect(createSpy).not.toHaveBeenCalled();
    expect(screen.getByText("Please select a contract category.")).toBeInTheDocument();
  });

  it("shows Confidential checkbox when allowed and sends confidential: true when checked", async () => {
    const user = userEvent.setup();
    const createSpy = vi.spyOn(api, "createContract").mockRejectedValue(
      new Error("stop after payload check"),
    );

    renderWizard({ canSetConfidential: true });
    await waitFor(() => expect(api.fetchSuppliers).toHaveBeenCalled());
    await waitFor(() => expect(api.fetchUsers).toHaveBeenCalled());

    const checkbox = screen.getByLabelText(/Confidential/);
    expect(checkbox).not.toBeChecked();
    await user.click(checkbox);
    expect(checkbox).toBeChecked();

    await user.type(screen.getByLabelText("Contract title *"), "NDA Counsel Retainer");
    await user.click(screen.getByLabelText("Supplier (active) *"));
    await user.click(screen.getByRole("option", { name: /Orbit Logistics/ }));
    await user.click(screen.getByLabelText("Contract owner *"));
    await user.click(screen.getByRole("option", { name: /Kavya Rao/ }));
    await user.type(screen.getByLabelText("Start date *"), "2026-01-01");
    await user.type(screen.getByLabelText("Expiry date *"), "2027-12-31");

    await user.click(screen.getByRole("button", { name: "Save & Continue to Document" }));

    await waitFor(() => expect(createSpy).toHaveBeenCalledTimes(1));
    expect(createSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        title: "NDA Counsel Retainer",
        confidential: true,
      }),
    );
  });

  it("hides Confidential checkbox when canSetConfidential is false", async () => {
    renderWizard({ canSetConfidential: false });
    await waitFor(() => expect(api.fetchSuppliers).toHaveBeenCalled());

    expect(screen.queryByLabelText(/Confidential/)).not.toBeInTheDocument();
  });
});

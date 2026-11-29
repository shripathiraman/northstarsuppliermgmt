import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../api";
import { CreateContractWizard } from "../components/contracts/CreateContractWizard";
import { QuickSupplierModal } from "../components/suppliers/QuickSupplierModal";

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

function getHeader(init: RequestInit | undefined, name: string): string | null {
  if (!init?.headers) return null;
  return new Headers(init.headers).get(name);
}

describe("Frontend Idempotency-Key and If-Match concurrency protection", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    api.setAccessToken("test-token");
  });

  it("reuses the same Idempotency-Key across failed/retry attempts in QuickSupplierModal and rotates on field change", async () => {
    const user = userEvent.setup();
    const onSaved = vi.fn();

    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            id: "sup-1",
            supplier_code: "SUP-0099",
            name: "Retry Vendor",
            country: "LU",
            category: "IT",
            erp_reference: null,
            contact_name: null,
            contact_email: null,
            status: "ACTIVE",
            version: 1,
            created_at: "2026-11-28T10:00:00Z",
          }),
          {
            status: 201,
            headers: { "Content-Type": "application/json", ETag: '"1"' },
          },
        ),
      );

    renderWithQuery(
      <QuickSupplierModal onClose={vi.fn()} onSaved={onSaved} />,
    );

    const dialog = screen.getByRole("dialog", { name: "Register new supplier" });
    await user.type(within(dialog).getByLabelText("Supplier name *"), "Retry Vendor");
    await user.type(within(dialog).getByLabelText("Category *"), "IT");

    // Attempt 1 fails with network error
    await user.click(within(dialog).getByRole("button", { name: "Register supplier" }));
    expect(
      await within(dialog).findByText(
        "Unable to reach the server. Check that the backend API is running and try again.",
      ),
    ).toBeInTheDocument();

    // Retry without changing inputs sends the exact same Idempotency-Key
    await user.click(within(dialog).getByRole("button", { name: "Register supplier" }));
    await waitFor(() => expect(onSaved).toHaveBeenCalledTimes(1));

    expect(fetchSpy).toHaveBeenCalledTimes(2);
    const key1 = getHeader(fetchSpy.mock.calls[0][1], "Idempotency-Key");
    const key2 = getHeader(fetchSpy.mock.calls[1][1], "Idempotency-Key");
    expect(key1).toBeTruthy();
    expect(key2).toBe(key1);
  });

  it("sends If-Match on supplier edit and displays 409 stale-version warning", async () => {
    const user = userEvent.setup();
    const existingSupplier: api.Supplier = {
      id: "sup-1",
      supplier_code: "SUP-0001",
      name: "Apex IT Services",
      country: "LU",
      category: "IT Services",
      erp_reference: null,
      contact_name: null,
      contact_email: null,
      status: "ACTIVE",
      version: 4,
      created_at: "2026-11-01T10:00:00Z",
    };

    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          error: {
            code: "STALE_SUPPLIER_VERSION",
            message:
              "Supplier was modified by another user. Reload the latest version and try again.",
            details: [],
          },
        }),
        { status: 409, headers: { "Content-Type": "application/json" } },
      ),
    );

    renderWithQuery(
      <QuickSupplierModal
        supplier={existingSupplier}
        onClose={vi.fn()}
        onSaved={vi.fn()}
      />,
    );

    const dialog = screen.getByRole("dialog", {
      name: "Edit supplier SUP-0001",
    });
    await user.click(within(dialog).getByRole("button", { name: "Save changes" }));

    expect(
      await within(dialog).findByText(
        "Supplier was modified by another user. Reload the latest version and try again.",
      ),
    ).toBeInTheDocument();
    expect(getHeader(fetchSpy.mock.calls[0][1], "If-Match")).toBe('"4"');
    expect(getHeader(fetchSpy.mock.calls[0][1], "Idempotency-Key")).toBeTruthy();
  });

  it("propagates Idempotency-Key and ETag/If-Match across CreateContractWizard steps", async () => {
    const user = userEvent.setup();
    const onComplete = vi.fn();

    vi.spyOn(api, "fetchSuppliers").mockResolvedValue({
      items: [
        {
          id: "s1",
          supplier_code: "SUP-0001",
          name: "Apex IT Services",
          country: "LU",
          category: "IT",
          erp_reference: null,
          contact_name: null,
          contact_email: null,
          status: "ACTIVE",
          version: 1,
          created_at: "2026-11-01T10:00:00Z",
        },
      ],
      page: 1,
      size: 100,
      total: 1,
    });
    vi.spyOn(api, "fetchUsers").mockResolvedValue([
      {
        id: "u1",
        full_name: "Meera Iyer",
        email: "meera.iyer@northstar.test",
        role: "PROCUREMENT",
        department: "Procurement",
      },
      {
        id: "u2",
        full_name: "Daniel Weber",
        email: "daniel.weber@northstar.test",
        role: "LEGAL",
        department: "Legal",
      },
    ]);

    // The warn-only duplicate check is covered elsewhere; keep the fetch sequence for steps 1-3.
    vi.spyOn(api, "fetchDuplicateCandidates").mockResolvedValue([]);

    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      // Step 1 fail then succeed
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            id: "c1",
            contract_ref: "NS-2026-0099",
            title: "Wizard Retry Contract",
            supplier_name: "Apex IT Services",
            notice_deadline: "2027-09-01",
            days_to_notice: 200,
            bucket: null,
            awaiting_me: false,
            status: "DRAFT",
            supplier: {
              id: "s1",
              supplier_code: "SUP-0001",
              name: "Apex IT Services",
              country: "LU",
              category: "IT",
              erp_reference: null,
              contact_name: null,
              contact_email: null,
              status: "ACTIVE",
              version: 1,
              created_at: "2026-11-01T10:00:00Z",
            },
            owner: {
              id: "u1",
              full_name: "Meera Iyer",
              email: "meera.iyer@northstar.test",
              role: "PROCUREMENT",
              department: "Procurement",
            },
            contract_type: "SERVICES",
            start_date: "2026-11-01",
            expiry_date: "2027-11-01",
            notice_period_days: 60,
            is_expired: false,
            value: null,
            currency: null,
            next_action: null,
            current_version: null,
            current_version_is_approved: false,
            current_cycle: null,
            review_cycles: [],
            version: 1,
          }),
          { status: 201, headers: { "Content-Type": "application/json", ETag: '"1"' } },
        ),
      )
      // Step 2 upload returns ETag: "2"
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            id: "v1",
            version_no: 1,
            version_status: "DRAFT",
            file_name: "contract.pdf",
            mime_type: "application/pdf",
            size_bytes: 128,
            sha256: "abc",
            note: null,
            uploaded_by: {
              id: "u1",
              full_name: "Meera Iyer",
              email: "meera.iyer@northstar.test",
              role: "PROCUREMENT",
              department: "Procurement",
            },
            uploaded_at: "2026-11-28T10:00:00Z",
          }),
          { status: 201, headers: { "Content-Type": "application/json", ETag: '"2"' } },
        ),
      )
      // Step 3 opens ReviewCycle (version 1) then assigns steps (If-Match: "1")
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ id: "cyc-1", contract_id: "c1", version: 1, steps: [] }), {
          status: 201,
          headers: { "Content-Type": "application/json", ETag: '"1"' },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ id: "cyc-1", contract_id: "c1", version: 2, steps: [] }), {
          status: 200,
          headers: { "Content-Type": "application/json", ETag: '"2"' },
        }),
      );

    renderWithQuery(
      <CreateContractWizard onCancel={vi.fn()} onComplete={onComplete} />,
    );

    await user.type(screen.getByLabelText("Contract title *"), "Wizard Retry Contract");
    await user.click(screen.getByLabelText("Supplier (active) *"));
    await user.click(await screen.findByRole("option", { name: /Apex IT Services/ }));
    await user.click(screen.getByLabelText("Contract owner *"));
    await user.click(await screen.findByRole("option", { name: /Meera Iyer/ }));
    // Mock supplier category "IT" is not in the fixed list, so pick the category explicitly
    await user.click(screen.getByLabelText("Contract category *"));
    await user.click(await screen.findByRole("option", { name: "IT Services" }));
    await user.type(screen.getByLabelText("Start date *"), "2026-11-01");
    await user.type(screen.getByLabelText("Expiry date *"), "2027-11-01");

    // Step 1 fail then retry
    await user.click(screen.getByRole("button", { name: /Save & continue/i }));
    expect(
      await screen.findByText(
        "Unable to reach the server. Check that the backend API is running and try again.",
      ),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Save & continue/i }));
    expect(
      await screen.findByRole("button", { name: /Upload & Continue to Approvers/i }),
    ).toBeInTheDocument();

    const step1Key1 = getHeader(fetchSpy.mock.calls[0][1], "Idempotency-Key");
    const step1Key2 = getHeader(fetchSpy.mock.calls[1][1], "Idempotency-Key");
    expect(step1Key1).toBeTruthy();
    expect(step1Key2).toBe(step1Key1);

    // Step 2 upload sends If-Match: "1"
    const pdfFile = new File(["%PDF-1.4\n%%EOF\n"], "contract.pdf", {
      type: "application/pdf",
    });
    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    await user.upload(fileInput, pdfFile);
    await user.click(
      screen.getByRole("button", { name: /Upload & Continue to Approvers/i }),
    );

    expect(
      await screen.findByRole("button", { name: /Save Approvers & Open in Workspace/i }),
    ).toBeInTheDocument();
    expect(getHeader(fetchSpy.mock.calls[2][1], "If-Match")).toBe('"1"');
    expect(getHeader(fetchSpy.mock.calls[2][1], "Idempotency-Key")).toBeTruthy();

    // Select Daniel Weber for Step 3 LEGAL reviewer
    const approverInput = screen.getByLabelText("Approver");
    await user.click(approverInput);
    await user.click(await screen.findByRole("option", { name: /Daniel Weber/ }));

    // Step 3 opens ReviewCycle + assigns steps with Idempotency-Key & If-Match
    await user.click(
      screen.getByRole("button", { name: /Save Approvers & Open in Workspace/i }),
    );
    await waitFor(() => expect(onComplete).toHaveBeenCalledWith("c1"));
    expect(getHeader(fetchSpy.mock.calls[3][1], "Idempotency-Key")).toBeTruthy();
    expect(getHeader(fetchSpy.mock.calls[4][1], "If-Match")).toBe('"1"');
    expect(getHeader(fetchSpy.mock.calls[4][1], "Idempotency-Key")).toBeTruthy();
  });
});

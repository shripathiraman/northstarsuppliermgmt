import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../api";
import { CreateContractWizard } from "../components/CreateContractWizard";

function renderWizard() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <CreateContractWizard onCancel={vi.fn()} onComplete={vi.fn()} />
    </QueryClientProvider>,
  );
}

describe("CreateContractWizard date validation", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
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
      ],
      page: 1,
      size: 100,
      total: 1,
    });
    vi.spyOn(api, "fetchUsers").mockResolvedValue([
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

    await screen.findByText(/Apex IT Services/);
    await user.type(screen.getByLabelText("Contract title *"), "Test Date Check");
    await user.selectOptions(screen.getByLabelText("Supplier (active) *"), "s1");
    await user.selectOptions(screen.getByLabelText("Contract owner *"), "u5");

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
});

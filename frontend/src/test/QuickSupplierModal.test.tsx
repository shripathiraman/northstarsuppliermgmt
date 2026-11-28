import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../api";
import { ApiError } from "../api";
import { QuickSupplierModal } from "../components/QuickSupplierModal";

function renderModal(onSaved = vi.fn()) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <QuickSupplierModal onClose={vi.fn()} onSaved={onSaved} />
    </QueryClientProvider>,
  );
}

describe("QuickSupplierModal email validation", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("blocks invalid contact email format inline and surfaces backend contact_email errors", async () => {
    const user = userEvent.setup();
    const createSpy = vi
      .spyOn(api, "createSupplier")
      .mockRejectedValueOnce(
        new ApiError(422, "VALIDATION_ERROR", "Supplier email rejected by API.", [
          { field: "contact_email", issue: "Supplier email rejected by API." },
        ]),
      );

    renderModal();
    const dialog = screen.getByRole("dialog", { name: "Register new supplier" });

    await user.type(within(dialog).getByLabelText("Supplier name *"), "Beta Logistics");
    await user.type(within(dialog).getByLabelText("Category *"), "Logistics");

    const emailInput = within(dialog).getByLabelText("Contact email");
    await user.type(emailInput, "bad-email@nodot");
    await user.click(within(dialog).getByRole("button", { name: "Register supplier" }));

    expect(createSpy).not.toHaveBeenCalled();
    expect(emailInput).toHaveAttribute("aria-invalid", "true");
    expect(within(dialog).getByRole("alert")).toHaveTextContent(
      "Please enter a valid email address",
    );

    // Fix format and simulate backend 422 contact_email detail
    await user.clear(emailInput);
    await user.type(emailInput, "ops@beta.test");
    await user.click(within(dialog).getByRole("button", { name: "Register supplier" }));

    await waitFor(() =>
      expect(within(dialog).getByRole("alert")).toHaveTextContent(
        "Supplier email rejected by API.",
      ),
    );
  });

  it("displays backend 409 duplicate supplier message via fetch and clear message when server is unreachable", async () => {
    const user = userEvent.setup();
    api.setAccessToken("fake-token");

    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            error: {
              code: "SUPPLIER_DUPLICATE",
              message: "A supplier with this name already exists in LU.",
              details: [],
            },
          }),
          { status: 409, headers: { "Content-Type": "application/json" } },
        ),
      )
      .mockRejectedValueOnce(new TypeError("Failed to fetch"));

    renderModal();
    const dialog = screen.getByRole("dialog", { name: "Register new supplier" });

    await user.type(within(dialog).getByLabelText("Supplier name *"), "Apex IT Services");
    await user.type(within(dialog).getByLabelText("Category *"), "IT Services");
    await user.click(within(dialog).getByRole("button", { name: "Register supplier" }));

    expect(
      await within(dialog).findByText("A supplier with this name already exists in LU."),
    ).toBeInTheDocument();

    // Network failure shows server-unreachable guidance rather than generic fallback
    await user.click(within(dialog).getByRole("button", { name: "Register supplier" }));
    expect(
      await within(dialog).findByText(
        "Unable to reach the server. Check that the backend API is running and try again.",
      ),
    ).toBeInTheDocument();

    fetchSpy.mockRestore();
  });
});

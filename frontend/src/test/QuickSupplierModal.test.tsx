import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../api";
import { ApiError } from "../api";
import { QuickSupplierModal } from "../components/suppliers/QuickSupplierModal";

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

describe("QuickSupplierModal country dropdown and ISO alpha-2 validation", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("lists all countries in dropdown, filters by country name or ISO code, and submits ISO alpha-2 code", async () => {
    const user = userEvent.setup();
    const onSaved = vi.fn();
    const createSpy = vi.spyOn(api, "createSupplier").mockResolvedValueOnce({
      id: "sup-1",
      supplier_code: "SUP-0099",
      name: "Berlin Cloud GmbH",
      country: "DE",
      category: "Cloud",
      erp_reference: null,
      contact_name: null,
      contact_email: null,
      status: "ACTIVE",
      created_at: "2026-11-28T10:00:00Z",
    });

    renderModal(onSaved);
    const dialog = screen.getByRole("dialog", { name: "Register new supplier" });
    const countryInput = within(dialog).getByLabelText("Country (ISO alpha-2) *");

    expect(countryInput).toHaveValue("Luxembourg (LU)");

    // Opening dropdown lists all 249 ISO 3166-1 alpha-2 countries
    await user.click(countryInput);
    const listbox = within(dialog).getByRole("listbox", { name: "Countries" });
    expect(within(listbox).getAllByRole("option")).toHaveLength(249);

    // Filter by ISO alpha-2 code
    await user.clear(countryInput);
    await user.type(countryInput, "JP");
    expect(within(listbox).getByRole("option", { name: /JP\s+Japan/ })).toBeInTheDocument();
    expect(within(listbox).queryByRole("option", { name: /LU\s+Luxembourg/ })).not.toBeInTheDocument();

    // Filter by country name and select Germany (DE)
    await user.clear(countryInput);
    await user.type(countryInput, "Germany");
    const germanyOption = within(listbox).getByRole("option", { name: /DE\s+Germany/ });
    await user.click(germanyOption);

    expect(countryInput).toHaveValue("Germany (DE)");

    await user.type(within(dialog).getByLabelText("Supplier name *"), "Berlin Cloud GmbH");
    await user.type(within(dialog).getByLabelText("Category *"), "Cloud");
    await user.click(within(dialog).getByRole("button", { name: "Register supplier" }));

    await waitFor(() =>
      expect(createSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          name: "Berlin Cloud GmbH",
          country: "DE",
          category: "Cloud",
        }),
      ),
    );
    expect(onSaved).toHaveBeenCalledWith(
      expect.objectContaining({ country: "DE" }),
    );
  });

  it("displays mandatory message when country is blank and ISO error when code is wrong or rejected by API", async () => {
    const user = userEvent.setup();
    const createSpy = vi
      .spyOn(api, "createSupplier")
      .mockRejectedValueOnce(
        new ApiError(
          422,
          "VALIDATION_ERROR",
          "Country must be a valid ISO 3166-1 alpha-2 code (for example, LU, DE, US).",
          [
            {
              field: "country",
              issue: "Country must be a valid ISO 3166-1 alpha-2 code (for example, LU, DE, US).",
            },
          ],
        ),
      );

    renderModal();
    const dialog = screen.getByRole("dialog", { name: "Register new supplier" });
    const countryInput = within(dialog).getByLabelText("Country (ISO alpha-2) *");

    await user.type(within(dialog).getByLabelText("Supplier name *"), "Atlantis Corp");
    await user.type(within(dialog).getByLabelText("Category *"), "IT");

    // Blank country displays mandatory error
    await user.clear(countryInput);
    await user.click(within(dialog).getByRole("button", { name: "Register supplier" }));
    expect(createSpy).not.toHaveBeenCalled();
    expect(countryInput).toHaveAttribute("aria-invalid", "true");
    expect(within(dialog).getByRole("alert")).toHaveTextContent(
      "Country is mandatory.",
    );

    // Wrong ISO code displays ISO alpha-2 error
    await user.type(countryInput, "XX");
    expect(within(dialog).getByText("No matching countries found.")).toBeInTheDocument();

    await user.click(within(dialog).getByRole("button", { name: "Register supplier" }));
    expect(createSpy).not.toHaveBeenCalled();
    expect(countryInput).toHaveAttribute("aria-invalid", "true");
    expect(within(dialog).getByRole("alert")).toHaveTextContent(
      "Country must be a valid ISO 3166-1 alpha-2 code (for example, LU, DE, US).",
    );

    // Fix to a valid country and verify API 422 country detail surfaces inline
    await user.clear(countryInput);
    await user.type(countryInput, "FR");
    await user.click(within(dialog).getByRole("button", { name: "Register supplier" }));

    await waitFor(() =>
      expect(within(dialog).getByRole("alert")).toHaveTextContent(
        "Country must be a valid ISO 3166-1 alpha-2 code (for example, LU, DE, US).",
      ),
    );
  });

  it("displays inline mandatory errors when Supplier name or Category are left blank on blur", async () => {
    const user = userEvent.setup();
    renderModal();
    const dialog = screen.getByRole("dialog", { name: "Register new supplier" });

    const nameInput = within(dialog).getByLabelText("Supplier name *");
    const categoryInput = within(dialog).getByLabelText("Category *");

    await user.click(nameInput);
    await user.tab();
    expect(nameInput).toHaveAttribute("aria-invalid", "true");
    expect(within(dialog).getByText("Supplier name is required.")).toBeInTheDocument();

    await user.click(categoryInput);
    await user.tab();
    expect(categoryInput).toHaveAttribute("aria-invalid", "true");
    expect(within(dialog).getByText("Category is required.")).toBeInTheDocument();
  });
});

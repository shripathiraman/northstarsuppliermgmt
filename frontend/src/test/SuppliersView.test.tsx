import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../api";
import { SuppliersView } from "../components/suppliers/SuppliersView";

function makeSupplier(index: number, country: string): api.Supplier {
  const num = String(index).padStart(4, "0");
  return {
    id: `s-${index}`,
    supplier_code: `SUP-${num}`,
    name: `Supplier ${num}`,
    country,
    category: "IT Services",
    erp_reference: `ERP-${num}`,
    contact_name: `Contact ${num}`,
    contact_email: `contact${index}@supplier.test`,
    status: "ACTIVE",
    created_at: "2026-09-01T09:00:00Z",
  };
}

function renderSuppliers(canWrite = true) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <SuppliersView canWrite={canWrite} />
    </QueryClientProvider>,
  );
}

describe("SuppliersView country names and lazy-loaded pagination", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("displays full country names instead of ISO alpha-2 codes", async () => {
    vi.spyOn(api, "fetchSuppliers").mockResolvedValueOnce({
      items: [
        makeSupplier(1, "LU"),
        makeSupplier(2, "BE"),
        makeSupplier(3, "DE"),
        makeSupplier(4, "FR"),
      ],
      page: 1,
      size: 25,
      total: 4,
    });

    renderSuppliers();

    expect(await screen.findByText("Luxembourg")).toBeInTheDocument();
    expect(screen.getByText("Belgium")).toBeInTheDocument();
    expect(screen.getByText("Germany")).toBeInTheDocument();
    expect(screen.getByText("France")).toBeInTheDocument();

    expect(screen.queryByText("LU")).not.toBeInTheDocument();
    expect(screen.queryByText("BE")).not.toBeInTheDocument();
    expect(screen.queryByText("DE")).not.toBeInTheDocument();
    expect(screen.queryByText("FR")).not.toBeInTheDocument();
    expect(screen.getByText("Showing 1–4 of 4 suppliers")).toBeInTheDocument();
  });

  it("lazily fetches each page on demand and supports changing rows per page", async () => {
    const user = userEvent.setup();
    const allSuppliers = Array.from({ length: 30 }, (_, idx) =>
      makeSupplier(idx + 1, idx % 2 === 0 ? "LU" : "DE"),
    );

    const fetchSpy = vi
      .spyOn(api, "fetchSuppliers")
      .mockImplementation(async (params = {}) => {
        const page = params.page ?? 1;
        const size = params.size ?? 25;
        const start = (page - 1) * size;
        return {
          items: allSuppliers.slice(start, start + size),
          page,
          size,
          total: allSuppliers.length,
        };
      });

    renderSuppliers();

    await screen.findByText("SUP-0001");
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    expect(fetchSpy).toHaveBeenLastCalledWith({
      q: undefined,
      status: undefined,
      page: 1,
      size: 25,
    });
    expect(screen.queryByText("SUP-0026")).not.toBeInTheDocument();
    expect(screen.getByText("Showing 1–25 of 30 suppliers")).toBeInTheDocument();

    const pagination = screen.getByRole("navigation", {
      name: "Table pagination",
    });
    expect(within(pagination).getByRole("button", { name: "Previous" })).toBeDisabled();

    // Navigate to page 2 -> lazily fetches page 2
    await user.click(within(pagination).getByRole("button", { name: "Page 2" }));

    expect(await screen.findByText("SUP-0026")).toBeInTheDocument();
    expect(screen.queryByText("SUP-0001")).not.toBeInTheDocument();
    expect(fetchSpy).toHaveBeenLastCalledWith({
      q: undefined,
      status: undefined,
      page: 2,
      size: 25,
    });
    expect(screen.getByText("Showing 26–30 of 30 suppliers")).toBeInTheDocument();
    expect(within(pagination).getByRole("button", { name: "Next" })).toBeDisabled();

    // Change page size to 10 -> resets to page 1 and fetches size 10
    await user.selectOptions(
      within(pagination).getByLabelText("Rows per page"),
      "10",
    );

    await waitFor(() =>
      expect(fetchSpy).toHaveBeenLastCalledWith({
        q: undefined,
        status: undefined,
        page: 1,
        size: 10,
      }),
    );
    expect(await screen.findByText("SUP-0001")).toBeInTheDocument();
    expect(screen.queryByText("SUP-0011")).not.toBeInTheDocument();
    expect(screen.getByText("Showing 1–10 of 30 suppliers")).toBeInTheDocument();

    // Search resets to page 1 after moving to page 2
    await user.click(within(pagination).getByRole("button", { name: "Next" }));
    await screen.findByText("SUP-0011");

    await user.type(screen.getByLabelText("Search suppliers"), "SUP-0001");
    await waitFor(() =>
      expect(fetchSpy).toHaveBeenLastCalledWith({
        q: "SUP-0001",
        status: undefined,
        page: 1,
        size: 10,
      }),
    );
  });
});

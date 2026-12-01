import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { SupplierOverview } from "../api";
import { SupplierPage } from "../pages/SupplierPage";

const sampleOverview: SupplierOverview = {
  supplier: {
    id: "s5",
    supplier_code: "SUP-0005",
    name: "Meridian Facilities",
    country: "LU",
    category: "Facilities",
    erp_reference: "ERP-VEND-10425",
    contact_name: "Paul Kieffer",
    contact_email: "billing@meridian-fac.test",
    status: "BLOCKED",
    risk_rating: "HIGH",
    risk_note: "Three missed response SLAs",
    status_reason: "Repeated SLA breaches – under review",
    erp_verified: true,
    version: 2,
    created_at: "2026-11-01T00:00:00Z",
  },
  contracts: [
    {
      id: "c5",
      contract_ref: "NS-2026-0005",
      title: "Meridian Facilities – Cleaning",
      supplier_name: "Meridian Facilities",
      notice_deadline: "2027-01-15",
      days_to_notice: 48,
      bucket: "DUE_SOON",
      awaiting_me: false,
      status: "ACTIVE",
    },
  ],
  totals: {
    visible_contract_count: 1,
    value_by_currency: [{ currency: "EUR", total: "60000.00" }],
    next_notice_deadline: "2027-01-15",
    renewals_due_90d: 1,
    open_review_cycles: 0,
  },
};

function renderPage(canWrite: boolean) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <SupplierPage
        supplierId="s5"
        canWrite={canWrite}
        onBack={vi.fn()}
        onOpenContract={vi.fn()}
      />
    </QueryClientProvider>,
  );
}

describe("SupplierPage (CC-07 T7)", () => {
  it("AC-18.5..AC-18.7 renders Supplier 360 KPIs and shows lifecycle controls only for write roles", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/overview")) {
        return Promise.resolve(
          new Response(JSON.stringify(sampleOverview), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      return Promise.resolve(
        new Response(JSON.stringify({ items: [], page: 1, size: 25, total: 0 }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      );
    });

    const { unmount } = renderPage(true);

    await waitFor(() => {
      expect(screen.getByText("Meridian Facilities")).toBeInTheDocument();
    });
    expect(screen.getByText("SUP-0005")).toBeInTheDocument();
    expect(screen.getByText("Risk: HIGH")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Unblock" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Set risk" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Unblock" }));
    expect(screen.getByText("Unblock supplier")).toBeInTheDocument();

    unmount();

    // Non-write role sees no lifecycle or risk controls
    renderPage(false);
    await waitFor(() => {
      expect(screen.getByText("Meridian Facilities")).toBeInTheDocument();
    });
    expect(screen.queryByRole("button", { name: "Unblock" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Set risk" })).toBeNull();

    vi.restoreAllMocks();
  });
});

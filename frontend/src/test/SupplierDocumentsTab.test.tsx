import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { DocumentListItem, PaginatedResponse, SupplierOverview } from "../api";
import { SupplierPage } from "../pages/SupplierPage";

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api")>();
  return {
    ...actual,
    fetchSupplierOverview: vi.fn(),
    fetchSupplierActivity: vi.fn(),
    fetchDocuments: vi.fn(),
  };
});

import * as api from "../api";

const expiredOverview: SupplierOverview = {
  supplier: {
    id: "s5",
    supplier_code: "SUP-0005",
    name: "Meridian Facilities",
    country: "LU",
    category: "Facilities",
    erp_reference: "ERP-VEND-10425",
    contact_name: "Paul Kieffer",
    contact_email: "billing@meridian-fac.test",
    status: "ACTIVE",
    risk_rating: "LOW",
    erp_verified: true,
    compliance_expired: true,
    version: 1,
    created_at: "2026-11-01T00:00:00Z",
  },
  contracts: [],
  totals: {
    visible_contract_count: 0,
    value_by_currency: [],
    next_notice_deadline: null,
    renewals_due_90d: 0,
    open_review_cycles: 0,
  },
  compliance_expired: true,
  compliance: {
    expired: [
      {
        id: "d1",
        title: "Public Liability Insurance",
        doc_type: "INSURANCE_CERTIFICATE",
        expiry_date: "2025-11-18",
        days_remaining: -10,
      },
    ],
    expiring_60d: [],
  },
};

const supplierDocs: PaginatedResponse<DocumentListItem> = {
  items: [
    {
      id: "d1",
      owner_type: "SUPPLIER",
      contract_id: null,
      supplier_id: "s5",
      owner_label: "Meridian Facilities",
      doc_type: "INSURANCE_CERTIFICATE",
      title: "Public Liability Insurance",
      description: null,
      expiry_date: "2025-11-18",
      status: "ACTIVE",
      archived_reason: null,
      current_version_no: 1,
      current_version: {
        id: "v1",
        version_no: 1,
        file_name: "ins.pdf",
        mime_type: "application/pdf",
        size_bytes: 1024,
        sha256: "abc",
        note: null,
        uploaded_by: {
          id: "u1",
          email: "meera.iyer@northstar.test",
          full_name: "Meera Iyer",
          role: "PROCUREMENT",
          department: "Procurement",
        },
        uploaded_at: "2026-11-20T09:00:00Z",
        superseded_at: null,
        extraction_status: "EXTRACTED",
        extraction_error: null,
      },
      created_at: "2026-11-20T09:00:00Z",
      updated_at: "2026-11-20T09:00:00Z",
      version: 1,
    },
  ],
  page: 1,
  size: 100,
  total: 1,
};

describe("SupplierDocumentsTab", () => {
  it("AC-19.11 shows Compliance expired badge and supplier Documents tab with status chip", async () => {
    vi.mocked(api.fetchSupplierOverview).mockResolvedValue(expiredOverview);
    vi.mocked(api.fetchSupplierActivity).mockResolvedValue({
      items: [],
      page: 1,
      size: 25,
      total: 0,
    });
    vi.mocked(api.fetchDocuments).mockResolvedValue(supplierDocs);

    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={qc}>
        <SupplierPage
          supplierId="s5"
          canWrite={true}
          onBack={vi.fn()}
          onOpenContract={vi.fn()}
        />
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText("Compliance expired")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("tab", { name: /documents/i }));

    await waitFor(() => {
      expect(screen.getByText("Public Liability Insurance")).toBeInTheDocument();
      expect(screen.getByText("Expired")).toBeInTheDocument();
      expect(screen.getByText("Searchable")).toBeInTheDocument();
    });
  });
});

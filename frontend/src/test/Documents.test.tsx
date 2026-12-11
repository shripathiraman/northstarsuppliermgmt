import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { DocumentListItem, PaginatedResponse, UserSummary } from "../api";
import { DocumentsPage } from "../pages/DocumentsPage";

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api")>();
  return {
    ...actual,
    fetchDocuments: vi.fn(),
    searchInsideDocuments: vi.fn(),
  };
});

import * as api from "../api";

const procUser: UserSummary = {
  id: "u1",
  email: "meera.iyer@northstar.test",
  full_name: "Meera Iyer",
  role: "PROCUREMENT",
  department: "Procurement",
};

const legalUser: UserSummary = {
  id: "u2",
  email: "daniel.weber@northstar.test",
  full_name: "Daniel Weber",
  role: "LEGAL",
  department: "Legal",
};

const sampleDocs: PaginatedResponse<DocumentListItem> = {
  items: [
    {
      id: "lib1",
      owner_type: "LIBRARY",
      contract_id: null,
      supplier_id: null,
      owner_label: "Library",
      doc_type: "POLICY",
      title: "Procurement SOP v2",
      description: "Standard operating procedure",
      expiry_date: null,
      status: "ACTIVE",
      archived_reason: null,
      current_version_no: 1,
      current_version: {
        id: "v-lib1",
        version_no: 1,
        file_name: "sop.pdf",
        mime_type: "application/pdf",
        size_bytes: 2048,
        sha256: "abc",
        note: null,
        uploaded_by: procUser,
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
  size: 25,
  total: 1,
};

describe("DocumentsPage", () => {
  it("AC-19.4 shows Library grouped by type and hides Add library document for Legal", async () => {
    vi.mocked(api.fetchDocuments).mockResolvedValue(sampleDocs);
    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    const { rerender } = render(
      <QueryClientProvider client={qc}>
        <DocumentsPage currentUser={legalUser} />
      </QueryClientProvider>,
    );

    fireEvent.click(screen.getByRole("tab", { name: /library/i }));

    await waitFor(() => {
      expect(screen.getByText("Procurement SOP v2")).toBeInTheDocument();
    });
    expect(
      screen.queryByRole("button", { name: /add library document/i }),
    ).not.toBeInTheDocument();

    rerender(
      <QueryClientProvider client={qc}>
        <DocumentsPage currentUser={procUser} />
      </QueryClientProvider>,
    );
    expect(
      screen.getByRole("button", { name: /add library document/i }),
    ).toBeInTheDocument();
  });

  it("AC-19.10 switches to Inside documents search mode and shows snippets", async () => {
    vi.mocked(api.fetchDocuments).mockResolvedValue(sampleDocs);
    vi.mocked(api.searchInsideDocuments).mockResolvedValue([
      {
        source_kind: "DOCUMENT_VERSION",
        document_id: "lib1",
        contract_id: null,
        version_id: "v-lib1",
        title: "Procurement SOP v2",
        owner_label: "Library",
        version_no: 1,
        version_status: null,
        page_no: 2,
        section: null,
        snippet: "…written notice at least 60 days before expiry…",
      },
    ]);

    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={qc}>
        <DocumentsPage currentUser={legalUser} />
      </QueryClientProvider>,
    );

    // Switch back to All documents tab if URL was mutated
    fireEvent.click(screen.getByRole("tab", { name: /all documents/i }));
    fireEvent.click(screen.getByRole("button", { name: /inside documents/i }));

    fireEvent.change(screen.getByLabelText(/search documents/i), {
      target: { value: "60 days" },
    });

    await waitFor(() => {
      expect(
        screen.getByText(/written notice at least 60 days before expiry/i),
      ).toBeInTheDocument();
      expect(screen.getByText(/Page 2/i)).toBeInTheDocument();
    });
  });
});
